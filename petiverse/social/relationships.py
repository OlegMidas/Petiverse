class RelationshipManager:
    """Small session-local affinity scores for pairs of active instances."""

    def __init__(self):
        self.scores: dict[tuple[str, str], float] = {}

    @staticmethod
    def key(left: str, right: str) -> tuple[str, str]:
        return (left, right) if left < right else (right, left)

    def add(self, left: str, right: str, amount: float):
        key = self.key(left, right)
        self.scores[key] = min(1.0, self.scores.get(key, 0) + amount)

    def weight(self, left: str, right: str) -> float:
        return 1 + 0.28 * self.scores.get(self.key(left, right), 0)

    def remove(self, pet: str):
        self.scores = {
            pair: value for pair, value in self.scores.items() if pet not in pair
        }
