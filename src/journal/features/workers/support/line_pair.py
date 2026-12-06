from dataclasses import dataclass

PAIR_SEPARATOR = "="


@dataclass(frozen=True)
class LinePair:
    """Two inner repositories whose release lines go together, each named with the prefix its lines share, such as platform release/0. with mytimeflow release/1."""

    first: str
    first_line: str
    second: str
    second_line: str

    @classmethod
    def parsed(cls, lines: tuple[str, ...]) -> tuple["LinePair", ...]:
        """The pairs the setting's lines name, each written as platform release/0. = mytimeflow release/1.; a line of another shape names none."""
        sides = [[side.split() for side in line.split(PAIR_SEPARATOR)] for line in lines if line.count(PAIR_SEPARATOR) == 1]
        return tuple(cls(*first, *second) for first, second in sides if len(first) == 2 and len(second) == 2)

    def translated(self, branch: str, name: str) -> str:
        """The line of the repository name that goes with branch, a line of the pair's other repository; empty when there is none."""
        if name == self.second and branch.startswith(self.first_line):
            return self.second_line + branch.removeprefix(self.first_line)
        if name == self.first and branch.startswith(self.second_line):
            return self.first_line + branch.removeprefix(self.second_line)
        return ""
