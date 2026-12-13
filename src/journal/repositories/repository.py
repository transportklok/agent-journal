from contextlib import AbstractContextManager, contextmanager
from dataclasses import fields
from functools import partial
from datetime import datetime
from typing import Callable, Generic, Iterable, TypeVar

from journal.repositories.read_caller import ReadCaller
from journal.models.support.column import Column
from journal.repositories.load_tally import LoadTally
from journal.db.connection import Connection
from journal.db.query import Query
from journal.db.schema import Schema
from journal.events.models.created import Created
from journal.events.models.creating import Creating
from journal.events.models.deleted import Deleted
from journal.events.models.deleting import Deleting
from journal.events.models.number_request import NumberRequest
from journal.events.models.purged import Purged
from journal.events.models.saved import Saved
from journal.events.models.saving import Saving
from journal.events.models.updated import Updated
from journal.events.rows.row_event import RowEvent
from journal.events.models.updating import Updating
from journal.events.bus import Bus
from journal.support.actor import Actor
from journal.support.rejection import Rejection
from journal.models.link import Link
from journal.models.model import Model
from journal.models.support.ref import Ref
from journal.support.title import Title
from journal.support.missing_row import MissingRow
from journal.support.time_source import TimeSource

M = TypeVar("M", bound=Model)


PAGE_ROWS = 100
MATCH_ROWS = 40


# the most digits a term may have to be read as a row number, so it fits an SQLite integer
MAX_NUMBER_DIGITS = 18


class Repository(Generic[M]):
    """Reads and writes one model's table. Every write names its actor, stamps the row with it, and tells the bus at each step: saving, creating or updating, created or updated, saved; deleting, deleted; the events a saved row names are dispatched once the outermost transaction commits, so the agents they reach never hold up another thread's write. A change takes the row as it was from a read the cache holds of it alone, before it reads the row by its number. While its rows are listed, it and every other repository read none but them, save a count."""

    model: type[M]

    def __init__(self, connection: Connection, bus: Bus, time_source: TimeSource) -> None:
        self.connection, self.bus, self.time_source = connection, bus, time_source
        self.columns: tuple[Column, ...] = Schema.columns(self.model)
        self.column_map = {column.name: column for column in self.columns}
        self.table = self.model.table()
        self.link_query = Query.build(Link)

    def query(self) -> Query:
        return Query.build(self.model)

    def find(self, id: int) -> M:
        rows = self._loaded(self.query().filter(id=id))
        if not rows:
            raise MissingRow(self.table, id)
        return rows[0]

    def is_stored(self, id: int) -> bool:
        return self.counted(self.query().filter(id=id)) > 0

    def all(self) -> list[M]:
        return self.newest(self.query())

    def rows(self) -> list[M]:
        return self.selected(self.query().order("id"))

    def stored_count(self) -> int:
        return self.stored_matching_count(self.query())

    def counted(self, query: Query) -> int:
        with self.connection.unlisted():
            return self.connection.result(*self._scoped(query).count())["value"]

    def stored_matching_count(self, query: Query) -> int:
        return self.connection.result(*query.count())["value"]

    def grouped_counts(self, query: Query, column: str) -> dict[str, int]:
        with self.connection.unlisted():
            return {row["value"]: row["total"] for row in self.connection.all(*self._scoped(query).grouped(column))}

    def column_values(self, query: Query, column: str) -> list:
        with self.connection.unlisted():
            return [row["value"] for row in self.connection.all(*self._scoped(query).select_values(column))]

    def grouped_sums(self, query: Query, column: str, *summed: str) -> dict[str, int]:
        with self.connection.unlisted():
            return {row["value"]: row["total"] for row in self.connection.all(*self._scoped(query).grouped_sum(column, *summed))}

    def listing(self) -> AbstractContextManager[None]:
        return self.connection.listing(self.model.storage())

    def selected(self, query: Query) -> list[M]:
        return self._selected(self._scoped(query))

    def filled_rows(self, column: str) -> list[M]:
        return self.selected(self.query().filter_unlisted(column, [""]).order("id"))

    def _scoped(self, query: Query) -> Query:
        return query

    def _selected(self, query: Query) -> list[M]:
        if query.row_limit > PAGE_ROWS:
            self.connection.large_reads.add(self.table, query.select()[0], ReadCaller.found(), query.row_limit)
            query = query.limit(PAGE_ROWS)
        rows = self._loaded(query)
        if query.row_limit == -1 and len(rows) > PAGE_ROWS:
            self.connection.large_reads.add(self.table, query.select()[0], ReadCaller.found(), len(rows))
        return rows

    def selected_ids(self, query: Query) -> list[int]:
        query = self._scoped(query)
        return self.connection.cached(query.tables(), *query.select_ids(), lambda rows: [self._loaded_id(row["id"]) for row in rows])

    def _loaded_id(self, row_id: int) -> int:
        LoadTally.counted(self.table, (row_id,))
        return row_id

    def _purged(self, query: Query) -> None:
        LoadTally.count_write(self.table)
        self.connection.execute(*query.delete())
        self.stored()

    def purged_rows(self, model: type[Model], query: Query, actor: Actor) -> None:
        rows = tuple(self.stored_model(model, row) for row in self.connection.all(*query.select()))
        if not rows:
            return
        self._purged(query)
        self.bus.dispatch(Purged(model=model, rows=rows, actor=actor))

    @staticmethod
    def stored_model(model: type[Model], row) -> Model:
        return model(**{column.name: value for column in Schema.columns(model) if (value := column.parsed(row[column.name])) is not None})

    def linked(self, type_name: str, ids: Iterable[int]) -> dict[int, list[Ref]]:
        return self._linked(self.link_query.filter(link_type=type_name).filter_listed("source", [f"{self.table}:{row_id}" for row_id in ids]))

    def linked_rows(self, ids: Iterable[int]) -> dict[int, list[Ref]]:
        return self._linked(self.link_query.filter_listed("source", [f"{self.table}:{row_id}" for row_id in ids]))

    def linking_counts(self, type_name: str, ids: Iterable[int]) -> dict[int, int]:
        query = self.link_query.filter(link_type=type_name).filter_listed("target", [f"{self.table}:{row_id}" for row_id in ids])
        with self.connection.unlisted():
            return {Ref.parse(row["value"]).id: row["total"] for row in self.connection.all(*query.grouped("target"))}

    def _linked(self, query: Query) -> dict[int, list[Ref]]:
        rows: dict[int, list[Ref]] = {}
        for link in self.connection.all(*query.order("id").select()):
            targets = rows.setdefault(Ref.parse(link["source"]).id, [])
            if (target := Ref.parse(link["target"])) not in targets:
                targets.append(target)
        return rows

    def matching(self, **fields) -> list[M]:
        return self.newest(self.query().filter(**fields))

    def single(self, **fields) -> M:
        rows = self.matching(**fields)
        if not rows:
            raise MissingRow(self.table, ", ".join(map(str, fields.values())))
        return rows[0]

    def all_matching(self, **fields) -> list[M]:
        return self.selected(self.query().filter(**fields).order("id"))

    def newest(self, query: Query) -> list[M]:
        return list(reversed(self.selected(query.order_descending("id").limit(PAGE_ROWS))))

    def numbered(self, ids) -> list[M]:
        ids = list(ids)
        if not ids:
            return []
        rows = {row.id: row for row in self.selected(self.query().filter_listed("id", ids))}
        return [rows[n] for n in ids if n in rows]

    def search(self, terms: list[str], limit: int = MATCH_ROWS, by_number: bool = False) -> list[M]:
        return self.search_rows(self.query(), terms, limit, by_number)

    def search_rows(self, query: Query, terms: list[str], limit: int = MATCH_ROWS, by_number: bool = False) -> list[M]:
        for word in terms:
            numbered = (self.query().filter(id=int(word)),) if by_number and word.isascii() and word.isdecimal() and len(word) <= MAX_NUMBER_DIGITS else ()
            query = query.filter_alternatives(*(self.query().filter_containing(name, word) for name in self.model.text_fields), *numbered)
        return self.selected(query.order_descending("id").limit(limit))

    def page(self, limit: int, previous: int | None = None, **fields) -> list[M]:
        query = self.query().filter(**fields)
        if previous is not None:
            query = query.filter_less("id", previous)
        return self.selected(query.order_descending("id").limit(limit))

    def scoped_page(self, limit: int, previous: int | None = None) -> list[M]:
        return self.page(limit, previous)

    @contextmanager
    def writing(self):
        with self.connection.transaction():
            yield

    def save(self, row: M, actor: Actor) -> M:
        if row.is_refused():
            raise Rejection(row.refusal())
        with self.connection.transaction():
            self.bus.dispatch(Saving(model=row, actor=actor))
            saved = self._insert(row.with_events((*row.events, *row.creation_events())), actor, self._time()) if row.is_new else self._update(row, actor)
            self.bus.dispatch(Saved(model=saved, actor=actor))
        return self.dispatched(saved, actor)

    def imported(self, row: M, time: datetime, actor: Actor) -> M:
        with self.connection.transaction():
            self.bus.dispatch(Saving(model=row, actor=actor))
            saved = self._insert(row, actor, time)
            self.bus.dispatch(Saved(model=saved, actor=actor))
            return saved

    def touch(self, row: M, actor: Actor, **fields) -> M:
        with self.connection.transaction():
            prior_row = self._prior(row)
            stamped = prior_row.with_(**fields, updated_at=self._time(), updater=actor)
            reads = self._rewritable(stamped)
            LoadTally.count_write(self.table)
            self.connection.execute(*self.query().filter(id=stamped.id).update(**{name: getattr(stamped, name) for name in (*fields, "updated_at", "updater")}))
            self.stored()
            self._rewritten(reads, stamped)
            self.bus.dispatch(Updated(model=stamped, actor=actor, previous=prior_row))
            return stamped

    def rewritten(self, row: M, actor: Actor, change: Callable[[M], M]) -> M:
        with self.connection.transaction():
            time = self.find(row.row_id)
            changed = change(time)
            differing = {f.name: getattr(changed, f.name) for f in fields(changed) if f.metadata.get("column", True) and getattr(changed, f.name) != getattr(time, f.name)}
            touched = self.touch(time, actor, **differing).with_events(changed.events)
        return self.dispatched(touched, actor)

    def touched(self, row: M, actor: Actor, field_map: Callable[[M], dict]) -> M:
        with self.connection.transaction():
            time = self.find(row.row_id)
            return self.touch(time, actor, **field_map(time))

    def delete(self, row: M, actor: Actor) -> None:
        with self.connection.transaction():
            self.bus.dispatch(Deleting(model=row, actor=actor))
            self._purged(self.query().filter(id=row.id))
            self.stored()
            self.bus.dispatch(Deleted(model=row, actor=actor))
            self.dispatched(row, actor)

    def _parsed(self, fields: dict) -> dict:
        return {name: self.column_map[name].parsed(value) for name, value in self._current_names(fields).items() if name in self.column_map and name != "id"}

    def _current_names(self, fields: dict) -> dict:
        return {self.model.column_renames.get(name, name): value for name, value in fields.items()}

    def remove(self, id: int, actor: Actor) -> None:
        self.delete(self.find(id), actor)

    def _insert(self, row: M, actor: Actor, time: datetime) -> M:
        Title.check_target(row)
        stamped = row.with_(created_at=time, creator=actor, updated_at=time, updater=actor)
        self.bus.dispatch(Creating(model=stamped, actor=actor))
        number = self._number(stamped)
        values = {"id": number, **self._column_values(stamped)} if number else self._column_values(stamped)
        LoadTally.count_write(self.table)
        cursor = self.connection.execute(*self.query().insert(**values))
        created = stamped.with_(id=cursor.lastrowid)
        self.stored()
        self.bus.dispatch(Created(model=created, actor=actor))
        return created

    def _number(self, row: M) -> int:
        return next((answer for answer in self.bus.dispatch(NumberRequest(model=row)) if answer), 0)

    def _update(self, row: M, actor: Actor) -> M:
        stamped = row.with_(updated_at=self._time(), updater=actor)
        prior_row = self._prior(row)
        Title.check_target(row, prior_row)
        self.bus.dispatch(Updating(model=stamped, actor=actor))
        reads = self._rewritable(stamped)
        LoadTally.count_write(self.table)
        self.connection.execute(*self.query().filter(id=stamped.id).update(**self._column_values(stamped)))
        self.stored()
        self._rewritten(reads, stamped)
        self.bus.dispatch(Updated(model=stamped, actor=actor, previous=prior_row))
        return stamped

    def dispatched(self, row: M, actor: Actor) -> M:
        for event in row.events:
            self.connection.commit_callback(partial(self.bus.dispatch, self._placed_event(event, row, actor) if isinstance(event, RowEvent) else event))
        return row.without_events()

    def _placed_event(self, event: RowEvent, row: M, actor: Actor) -> RowEvent:
        return event.placed(getattr(row, "environment_id", 0), row.creation_time.timestamp(), row.row_id, actor.stamp)

    def stored(self) -> None:
        self.connection.changed(self.model.storage())

    def _loaded(self, query: Query) -> list[M]:
        return self.connection.cached(query.tables(), *query.select(), lambda rows: [self._load(row, query.omitted) for row in rows])

    def _column_values(self, row: M) -> dict:
        return {column.name: getattr(row, column.name) for column in self.columns if column.name != "id"}

    def _load(self, row, omitted: tuple[str, ...]) -> M:
        LoadTally.counted(self.table, row)
        return self._parsed_row(lambda column: None if column.name in omitted else row[column.name])

    def _parsed_row(self, stored: Callable[[Column], object]) -> M:
        return self.model(**{column.name: value for column in self.columns if (value := column.parsed(stored(column))) is not None})

    def _row_reads(self, row: M) -> list[Query]:
        return []

    def _rewritable(self, row: M) -> list[Query]:
        return [self.query().filter(id=row.id), *(query for query, _ in self._cached_reads(row))]

    def _prior(self, row: M) -> M:
        cached = self._cached_reads(row)
        return cached[0][1] if cached else self.find(row.row_id)

    def _cached_reads(self, row: M) -> list[tuple[Query, M]]:
        reads = [(query, self.connection.stored_rows(query.tables(), *query.select())) for query in self._row_reads(row)]
        return [(query, rows[0]) for query, rows in reads if [cached_row.id for cached_row in rows] == [row.id]]

    def _rewritten(self, reads: list[Query], row: M) -> None:
        values = {column.name: column.sql(getattr(row, column.name)) for column in self.columns}
        if self.connection.has_secret(tuple(values.values())):
            return
        new_row = self._parsed_row(lambda column: values[column.name])
        for query in reads:
            self.connection.rewritten(query.tables(), *query.select(), [new_row])

    def _time(self) -> datetime:
        return self.time_source.moment()
