from types import SimpleNamespace

import pytest

from model.character import Character
from model.inventory import Inventory
from model.item import Item
from model.party import Party
from model.shop import ShopDefinition, ShopState
from ui.pages import item_management_page as page_module


class Widget(dict):
    def __init__(self, **kwargs):
        super().__init__(kwargs)
        self.children = []
        if isinstance(kwargs.get("parent"), Widget):
            kwargs["parent"].children.append(self)

    def getChildren(self):
        return list(self.children)

    def removeNode(self):
        self["parent"].children.remove(self)

    destroy = removeNode

    def setPos(self, *args):
        pass

    def clear_items(self):
        self.children.clear()

    def addItem(self, item):
        pass


class FakeLayoutLoader:
    def __init__(self, page, ui, values=None):
        self.widgets = {}

    def load(self, layout_name):
        base_frame = Widget()
        self.widgets["page_frame"] = Widget(parent=base_frame)
        self.widgets["content"] = Widget(parent=base_frame)
        self.widgets["status"] = Widget(parent=self.widgets["content"], text="")
        self.widgets["buttons"] = Widget(parent=base_frame)
        return self.widgets

    def instantiate_template(self, template_name, instance_name, values=None, overrides=None):
        values = values or {}
        parent = values.get(
            "action_bar_parent",
            self.widgets["buttons"] if template_name == "action_button" else self.widgets["content"],
        )
        widget = Widget(
            parent=parent,
            text=values.get("button_text", values.get("heading_text", "")),
            command=values.get("button_command"),
            extraArgs=values.get("button_args", []),
            pos=values.get("button_pos", values.get("heading_pos")),
        )
        name = f"{instance_name}.button"
        self.widgets[name] = widget
        return {name: widget}

    def forget_instance(self, instance_name):
        for name in tuple(self.widgets):
            if name.startswith(f"{instance_name}."):
                del self.widgets[name]


@pytest.fixture
def make_page(monkeypatch):
    monkeypatch.setattr(page_module, "LayoutLoader", FakeLayoutLoader)
    monkeypatch.setattr(page_module.ItemManagement, "accept", lambda *args: None)
    ui = SimpleNamespace(
        PANEL=None, BUTTON=1, SMALL=1, BODY=1, TITLE=1, INK=None, GOLD=None, PAPER=None,
        SAFE=(-1, 1, -1, 1), base_frame=Widget(), screen_bounds=(-1.33, 1.33, -1, 1),
        base_window=None, label_font=None,
    )
    return lambda characters, **kwargs: page_module.ItemManagement(
        object(), ui, characters, **kwargs
    )


@pytest.mark.parametrize("source_type", [list, Inventory])
def test_available_items_are_transferred_once_and_refreshed(make_page, source_type):
    item = Item("Gem", weight=1)
    source = source_type([item])
    character = Character()
    page = make_page([character], available_items=source)
    page.display()
    assert any(child.get("text") == "[T] ake Gem" for child in page.content.children)

    page.handle_shop(item)
    assert list(source) == []
    assert character.inventory.items == [item]
    assert not any(child.get("text") == "[T] ake Gem" for child in page.content.children)
    page.handle_shop(item)
    assert character.inventory.items == [item]


def test_failed_take_keeps_source_and_destination_unchanged(make_page):
    item = Item("Heavy", weight=2000)
    source = [item]
    character = Character()
    page = make_page([character], available_items=source)
    page.handle_shop(item)
    assert source == [item]
    assert character.inventory.items == []
    assert "capacity" in page.status["text"]


def test_empty_source_is_not_default_shop(make_page):
    page = make_page([Character()], available_items=[])
    page.display()
    assert not any(child.get("text", "").startswith("[T] ake") for child in page.content.children)


def test_refresh_observes_external_source_changes(make_page):
    source = []
    page = make_page([Character()], available_items=source)
    source.append(Item("Key", weight=1))
    page.refresh()
    assert any(child.get("text") == "[T] ake Key" for child in page.content.children)


def test_validation_failure_after_add_rolls_back(make_page, monkeypatch):
    item = Item("Gem", weight=1)
    source = [item]
    character = Character()
    page = make_page([character], available_items=source)

    def reject(character):
        raise page_module.EquipmentError("rejected")

    monkeypatch.setattr(page_module, "validate_encumbrance", reject)
    page.handle_shop(item)
    assert source == [item]
    assert character.inventory.items == []
    assert page.status["text"] == "rejected"


def test_default_shop_clones_templates(make_page):
    character = Character()
    page = make_page([character])
    template = page.SHOP_ITEMS[0]
    page.handle_shop(template)
    page.handle_shop(template)
    assert len(character.inventory.items) == 2
    assert all(item is not template for item in character.inventory.items)
    assert character.inventory.items[0] is not character.inventory.items[1]


def test_character_controls_distribute_items_across_party(make_page):
    characters = [Character() for _ in range(3)]
    for index, character in enumerate(characters):
        character.name = f"Hero {index}"
    items = [Item(f"Gem {index}", weight=1) for index in range(3)]
    page = make_page(characters, available_items=items.copy())
    page.display()

    for index, character in enumerate(characters):
        assert page.selected_character is character
        assert character.name in page.status["text"]
        page.handle_shop(items[index])
        if index < 2:
            next_button = next(b for b in page.buttons.children if b.get("text") == "Next character")
            next_button["command"](*next_button["extraArgs"])
    assert [character.inventory.items for character in characters] == [[item] for item in items]
    previous_button = next(b for b in page.buttons.children if b.get("text") == "Previous character")
    previous_button["command"](*previous_button["extraArgs"])
    assert page.selected_character is characters[1]
    assert "Gem 1" in page.status["text"]
    page.select_character(-1)
    page.select_character(-1)
    assert page.selected_character is characters[2]
    page.select_character(1)
    assert page.selected_character is characters[0]


def test_party_buttons_select_character_and_give_to_chosen_recipient(make_page):
    characters = [Character() for _ in range(3)]
    for index, character in enumerate(characters):
        character.name = f"Hero {index}"
    item = Item("Gem", weight=1)
    characters[0].inventory.add(item)
    page = make_page(characters, available_items=[])
    page.display()

    give = next(b for b in page.content.children if b.get("text") == "[G] ive")
    give["command"](*give["extraArgs"])
    assert characters[0].inventory.items == [item]
    recipient = next(b for b in page.content.children if b.get("text") == "Give to Hero 2")
    recipient["command"](*recipient["extraArgs"])
    assert characters[0].inventory.items == []
    assert characters[2].inventory.items == [item]

    select = next(b for b in page.content.children if b.get("text") == "Hero 2")
    select["command"](*select["extraArgs"])
    assert page.selected_character is characters[2]


def test_cancel_give_and_failed_transfer_keep_selection(make_page):
    source, target = Character(), Character()
    source.name, target.name = "Source", "Target"
    item = Item("Heavy", weight=1)
    source.inventory.add(item)
    page = make_page([source, target])
    page.display()
    page.handle_transfer(item)
    cancel = next(b for b in page.content.children if b.get("text") == "Cancel give")
    cancel["command"]()
    assert source.inventory.items == [item]
    assert not any(b.get("text") == "Give to Target" for b in page.content.children)

    page.handle_transfer(item)
    target.inventory.add(Item("Load", weight=1600))
    recipient = next(b for b in page.content.children if b.get("text") == "Give to Target")
    recipient["command"](*recipient["extraArgs"])
    assert source.inventory.items == [item]
    assert [i.name for i in target.inventory.items] == ["Load"]
    assert page.selected_character is source
    assert "capacity" in page.status["text"]


@pytest.mark.parametrize("characters", [[], [Character()]])
def test_character_controls_only_appear_for_multiple_characters(make_page, characters):
    page = make_page(characters)
    page.display()
    assert not any("character" in b.get("text", "").lower() for b in page.buttons.children)


def test_finite_items_back_warns_that_remaining_items_are_left(make_page, monkeypatch):
    item = Item("Gem", weight=1)
    source = [item]
    events = []
    monkeypatch.setattr(page_module.messenger, "send", events.append)
    monkeypatch.setattr(page_module.ItemManagement, "ignore", lambda *args: None)
    page = make_page([], available_items=source, done_event="treasure_done")
    page.display()
    back = next(b for b in page.buttons.children if "Leave remaining" in b.get("text", ""))
    back["command"]()
    assert source == [item]
    assert events == ["treasure_done"]


@pytest.mark.parametrize("event", ["main_menu_requested", "treasure_done"])
def test_back_emits_configured_event_even_without_characters(make_page, monkeypatch, event):
    events = []
    monkeypatch.setattr(page_module.messenger, "send", events.append)
    monkeypatch.setattr(page_module.ItemManagement, "ignore", lambda *args: None)
    kwargs = {} if event == "main_menu_requested" else {"done_event": event}
    page = make_page([], **kwargs)
    page.display()
    assert any(child.get("text") == "[B] Back" for child in page.buttons.children)
    page.handle_back()
    assert events == [event]


def test_party_pool_and_share_buttons(make_page):
    party = Party()
    first, second = Character(), Character()
    first.gold, second.gold = 7, 4
    party.members.extend([first, second])
    page = make_page(party.members, party=party, available_items=[])
    page.display()
    next(b for b in page.buttons.children if b.get("text") == "Pool gold and items")["command"]()
    assert (first.gold, second.gold, party.pooled_gold) == (0, 0, 11)
    assert "Party pool: 11" in page.status["text"]
    next(b for b in page.buttons.children if b.get("text") == "Share gold")["command"]()
    assert (first.gold, second.gold, party.pooled_gold) == (5, 5, 1)


def test_treasure_pool_makes_unequipped_items_available(make_page):
    from model.item import EquipmentSlot, ItemType

    party = Party()
    first, second = Character(), Character()
    party.members.extend([first, second])
    sword = Item("Sword", 1, item_type=ItemType.WEAPON)
    bag = Item("Bag", 1, container_capacity=10)
    gem = Item("Gem", 1)
    old = Item("Old pool item", 1)
    party.pooled_items.append(old)
    first.inventory.add(sword)
    first.inventory.equipped[EquipmentSlot.MAIN_HAND] = sword
    first.inventory.add(bag)
    first.inventory.add(gem, container=bag)
    treasure = []
    page = make_page(party.members, party=party, available_items=treasure)
    page.display()
    next(b for b in page.buttons.children if b.get("text") == "Pool gold and items")["command"]()
    assert first.inventory.items == [sword]
    assert treasure == [bag, gem]
    assert party.pooled_items == [old]
    page.select_character_index(1)
    page.handle_shop(gem)
    assert gem in second.inventory.items and treasure == [bag]


def test_shop_pool_consolidates_on_selected_character_and_reports_capacity(make_page):
    party = Party()
    first, second = Character(), Character()
    first.gold, second.gold, party.pooled_gold = 10, 20, 5
    party.members.extend([first, second])
    page = make_page(party.members, party=party, shop=ShopState.create(ShopDefinition()))
    page.display()
    page.select_character_index(1)
    page.handle_pool()
    assert (first.gold, second.gold, party.pooled_gold) == (0, 35, 0)
    page.handle_share()
    assert (first.gold, second.gold, party.pooled_gold) == (17, 17, 1)
    page.handle_pool()
    first.gold = 1600
    page.handle_pool()
    assert (first.gold, second.gold, party.pooled_gold) == (1600, 35, 0)
    assert "cannot carry" in page.status["text"]


def test_treasure_inventory_pool_checks_capacity_before_mutation(make_page):
    party = Party()
    hero, owner = Character(), Character()
    hero.gold = 5
    party.add_member(hero)
    item = Item("Gem", 10)
    hero.inventory.add(item)
    owner.gold = 1595
    page = make_page(party.members, party=party, available_items=owner.inventory)
    page.handle_pool()
    assert "capacity" in page.status["text"]
    assert hero.gold == 5 and hero.inventory.items == [item]
    assert not party.pooled_items and not owner.inventory.items


def test_treasure_pool_and_take_large_container(make_page):
    party = Party()
    hero = Character()
    party.add_member(hero)
    chest = Item("Chest", 10, container_capacity=20, container_size="large")
    hero.inventory.add(chest, in_hands=True)
    treasure = Inventory()
    page = make_page(party.members, party=party, available_items=treasure)
    page.handle_pool()
    assert list(treasure) == [chest]
    page.handle_shop(chest)
    assert hero.inventory.items == [chest] and not list(treasure)
    assert chest in hero.inventory.item_hands


def test_shop_buy_appraise_and_sell_actions(make_page):
    hero = Character()
    hero.gold = 10
    shop = ShopState.create(ShopDefinition((Item("Gem", 1, 4),), 10, appraisal_fee=1))
    page = make_page([hero], shop=shop)
    page.display()
    buy = next(b for b in page.content.children if b.get("text") == "[B] uy Gem (4 gp)")
    buy["command"](*buy["extraArgs"])
    assert (hero.gold, shop.funds) == (6, 14)
    item = hero.inventory.items[0]
    appraise = next(b for b in page.content.children if b.get("text") == "[A] ppraise")
    appraise["command"](*appraise["extraArgs"])
    assert "Gem: 4 gp" in page.status["text"]
    assert (hero.gold, shop.funds) == (5, 15)
    sell = next(b for b in page.content.children if b.get("text") == "[S] ell")
    sell["command"](*sell["extraArgs"])
    assert item not in hero.inventory.items
    assert (hero.gold, shop.funds) == (9, 11)


def test_shop_rejection_and_disabled_appraisal(make_page):
    hero = Character()
    item = Item("Gem", 1, 4)
    hero.inventory.add(item)
    shop = ShopState.create(ShopDefinition((item,), 0))
    page = make_page([hero], shop=shop)
    page.display()
    assert not any(b.get("text") == "[A] ppraise" for b in page.content.children)
    page.handle_buy(0)
    assert "insufficient" in page.status["text"]
    assert hero.inventory.items == [item]
    page.handle_sell(item)
    assert "insufficient shop funds" in page.status["text"]
    assert hero.inventory.items == [item]