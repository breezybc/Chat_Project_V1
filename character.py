class Character:
    """An AI-voiced character. The full profile (personality, goals, secrets
    and so on) comes from a story pack; prompts are built in prompts.py."""

    def __init__(self, profile):
        self.profile = profile
        self.name = profile["name"]
        self.personality = profile.get("personality", "")
        self.goals = profile.get("goals", [])
