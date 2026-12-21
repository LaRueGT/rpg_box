from model import race, alignment, pcclass, character
from rules import dice

class Party:
    def __init__(self):
        self.name = ""
        self.members:list[character.Character] = []
        self.pooled_gold = 0
        self.pooled_items = []

    def add_member(self, member:character.Character):
        if member not in self.members:
            self.members.append(member)

    @property
    def size(self):
        return len(self.members)

    def remove_member(self, member:character.Character):
        if member in self.members:
            self.members.remove(member)
