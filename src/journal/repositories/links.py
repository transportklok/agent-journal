from collections.abc import Sequence

from journal.db.query import Query
from journal.models.link import Link
from journal.support.actor import Actor
from journal.models.model import Model
from journal.models.support.ref import Ref
from journal.repositories.repository import Repository

# refs read in one query, each named twice, under SQLite's limit of values in one statement
REF_BATCH_SIZE = 10_000


class Links(Repository[Link]):
    model = Link

    def link_rows(self, model: Model) -> list[Link]:
        return self.selected(self.touching(model).order("id"))

    def type_links(self, type_name: str) -> list[Link]:
        return self.selected(self.query().filter(link_type=type_name).order("id"))

    def unlisted_kind_links(self, type_name: str) -> list[Link]:
        with self.connection.unlisted():
            return self.type_links(type_name)

    def targets(self, model: Model, type_name: str) -> list[Ref]:
        return [link.target for link in self.selected(self.query().filter(source=Ref.build(model), link_type=type_name).order("id"))]

    def all_targets(self, model: Model) -> list[Ref]:
        return [link.target for link in self.selected(self.query().filter(source=Ref.build(model)).order("id"))]

    def all_sources(self, model: Model) -> list[Ref]:
        return [link.source for link in self.selected(self.query().filter(target=Ref.build(model)).order("id"))]

    def model_links(self, column: str, models: Sequence[Model], type_name: str) -> list[Link]:
        return self.ref_links(column, [Ref.build(model) for model in models], type_name)

    def ref_links(self, column: str, refs: Sequence[Ref], type_name: str) -> list[Link]:
        if not refs:
            return []
        return self.selected(self.query().filter_listed(column, list(refs)).filter(link_type=type_name).order("id"))

    def ref_count(self, column: str, refs: Sequence[Ref], type_name: str, source_table: str) -> int:
        if not refs:
            return 0
        return sum(self.grouped_counts(self.query().filter_listed(column, list(refs)).filter(link_type=type_name).filter_prefix("source", f"{source_table}:"), "link_type").values())

    def target_counts(self, models: Sequence[Model], type_name: str) -> dict[int, int]:
        return self.counted_targets(models, self.query().filter(link_type=type_name))

    def target_counts_from(self, models: Sequence[Model], type_name: str, sources: Query) -> dict[int, int]:
        """How many links of the type each model is the target of, from the rows of the sources query alone."""
        links = self.query().filter(link_type=type_name)
        return self.counted_targets(models, links.filter_existing(sources.filter_name_column(links, "source")))

    def counted_targets(self, models: Sequence[Model], links: Query) -> dict[int, int]:
        if not models:
            return {}
        counted = self.grouped_counts(links.filter_listed("target", [Ref.build(model) for model in models]), "target")
        return {Ref.parse(ref).id: total for ref, total in counted.items()}

    def typed_targets(self, model: Model, type_name: str, table: str) -> list[Ref]:
        return [link.target for link in self.selected(self.query().filter(source=Ref.build(model), link_type=type_name).filter_prefix("target", f"{table}:").order("id"))]

    def typed_source_links(self, model: Model, type_name: str, table: str) -> list[Link]:
        return self.selected(self.query().filter(target=Ref.build(model), link_type=type_name).filter_prefix("source", f"{table}:").order("id"))

    def typed_sources(self, model: Model, type_name: str, table: str) -> list[Ref]:
        return [ref for ref in self.sources(model, type_name) if ref.type == table]

    def source_links(self, model: Model, type_name: str) -> list[Link]:
        return self.selected(self.query().filter(source=Ref.build(model), link_type=type_name).order("id"))

    def sources(self, model: Model, type_name: str) -> list[Ref]:
        return self.ref_sources(Ref.build(model), type_name)

    def ref_sources(self, target: Ref, type_name: str) -> list[Ref]:
        return [link.source for link in self.selected(self.query().filter(target=target, link_type=type_name).order("id"))]

    def sources_except(self, model: Model, type_name: str, refs: Sequence[Ref]) -> list[Ref]:
        if not refs:
            return self.sources(model, type_name)
        return [link.source for link in self.selected(self.query().filter(target=Ref.build(model), link_type=type_name).filter_unlisted("source", list(refs)).order("id"))]

    def linked(self, source: Ref, target: Ref, type_name: str, actor: Actor) -> Link:
        with self.writing():
            existing = self.matching(source=source, target=target, link_type=type_name)
            return existing[0] if existing else self.save(Link(source=source, target=target, link_type=type_name), actor)

    def connecting(self, source: Model, target: Model) -> list[Link]:
        return self.matching(source=Ref.build(source), target=Ref.build(target))

    def remove_links(self, model: Model, actor: Actor) -> None:
        ref = Ref.build(model)
        self.purged_rows(Link, self.query().filter(source=ref), actor)
        self.purged_rows(Link, self.query().filter(target=ref), actor)

    def row_links(self, models: Sequence[Model]) -> list[Link]:
        refs = [Ref.build(model) for model in models]
        ref_batches = [refs[start:start + REF_BATCH_SIZE] for start in range(0, len(refs), REF_BATCH_SIZE)]
        return list({link.id: link for ref_batch in ref_batches for link in self.selected(self.query().filter_alternatives(self.query().filter_listed("source", ref_batch), self.query().filter_listed("target", ref_batch)))}.values())

    def touching(self, model: Model) -> Query:
        ref = Ref.build(model)
        return self.query().filter_alternatives(self.query().filter(source=ref), self.query().filter(target=ref))
