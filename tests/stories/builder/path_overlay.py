from dataclasses import dataclass, field

# two stories sharing this share of their distinct steps walk one path: the shared part belongs in a fixture
FAILING_SHARE = 0.8
# from this share on a pair is named in the report, drifting together
WARNING_SHARE = 0.6
# two stories from one fixture that open with this many of the same steps share them in a fixture of their own
SHARED_OPENING_STEPS = 3


@dataclass
class PathOverlay:
    """The paths of a run's stories laid over each other, one provider at a time: a story whose every step, and every step taken right after another, another story also makes reaches nothing of its own, so a stop let through after a wait differs from one refused after it, and the same steps from another fixture are a path of their own; and two that share most of their distinct steps walk one path; each finding names the stories and where their paths part."""

    paths: dict[str, list[str]] = field(default_factory=dict)

    def add(self, name: str, path: list[str]) -> None:
        self.paths[name] = path

    def failures(self) -> list[str]:
        return [*self.redundant(), *self.alike_pairs(FAILING_SHARE), *self.shared_openings()]

    def shared_openings(self) -> list[str]:
        names, lines = sorted(self.paths), []
        for index, first in enumerate(names):
            for second in names[index + 1:]:
                opening = self.common_start(self.paths[first], self.paths[second]) - 1
                if self.paths[first][:1] == self.paths[second][:1] and opening >= SHARED_OPENING_STEPS:
                    lines.append(f"{first} and {second} open with the same {opening} steps ({', '.join(self.paths[first][1:opening + 1])}): move them into a fixture both start from")
        return lines

    def warnings(self) -> list[str]:
        failures = set(self.alike_pairs(FAILING_SHARE))
        return [line for line in self.alike_pairs(WARNING_SHARE) if line not in failures]

    def redundant(self) -> list[str]:
        elements = {name: self.elements(path) for name, path in self.paths.items() if path}
        lines = []
        for name, steps in elements.items():
            covering = [other for other, other_steps in elements.items() if other != name and steps <= other_steps]
            if covering:
                lines.append(f"{name} reaches nothing the other stories do not; covered by {', '.join(covering)}")
        return lines

    def alike_pairs(self, share: float) -> list[str]:
        names, lines = sorted(self.paths), []
        for index, first in enumerate(names):
            for second in names[index + 1:]:
                shared = self.share(self.paths[first], self.paths[second])
                if shared >= share:
                    lines.append(f"{first} and {second} share {round(shared * 100)}% of their path, the same for their first {self.common_start(self.paths[first], self.paths[second])} steps: move the shared steps into a fixture and start both from it")
        return lines

    @classmethod
    def share(cls, first: list[str], second: list[str]) -> float:
        union = cls.elements(first) | cls.elements(second)
        return len(cls.elements(first) & cls.elements(second)) / len(union) if union else 0.0

    @staticmethod
    def elements(path: list[str]) -> set[str]:
        start = path[0] if path else ""
        return {f"{start}: {step}" for step in path} | {f"{start}: {step} then {following}" for step, following in zip(path, path[1:])}

    @staticmethod
    def common_start(first: list[str], second: list[str]) -> int:
        return next((index for index, (first_step, second_step) in enumerate(zip(first, second)) if first_step != second_step), min(len(first), len(second)))
