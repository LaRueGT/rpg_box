from types import SimpleNamespace

import pytest

from client_support import connect, party_of, room_session
from model.character import Character
from model.item import EquipmentSlot, Item, ItemType
from model.party import Party
from model.shop import ShopDefinition, ShopState
from rules import equipment_rules, inventory_rules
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

    def setZ(self, *args):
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
        content = self.widgets["content"]
        self.widgets["title"] = Widget(parent=content, text="")
        self.widgets["item_heading"] = Widget(parent=content, text="")
        self.widgets["location_heading"] = Widget(parent=content, text="")
        self.widgets["stats"] = Widget(parent=content, text="")
        self.widgets["status"] = Widget(parent=content, text="")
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
            text=values.get("button_text", values.get("heading_text", values.get("label_text", ""))),
            command=values.get("button_command"),
            extraArgs=values.get("button_args", []),
            pos=values.get("button_pos", values.get("heading_pos", values.get("label_pos"))),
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

    def make(characters, treasure=None, shop=None, party=None, **kwargs):
        if party is None:
            party = Party()
            party.members.extend(characters)
        session = room_session(party, pending_treasure=treasure)
        if shop is not None:
            session.pending_shop, session.shop_states = "store", {"store": shop}
        return page_module.ItemManagement(object(), ui, connect(session), **kwargs)

    return make


def _offered(page, index=0):
    return page.client.state.inventory.available[index].id


def _carried(page, index=0):
    return page.selected_character.items[index].id


def _press(container, text):
    button = next(b for b in container.children if b.get("text") == text)
    button["command"](*button["extraArgs"])


def _press_item(container, text, item_id):
    button = next(
        b for b in container.children
        if b.get("text") == text and b.get("extraArgs") == [item_id]
    )
    button["command"](*button["extraArgs"])


def _texts(container):
    return [child.get("text", "") for child in container.children]


def test_available_items_are_transferred_once_and_refreshed(make_page):
    item = Item("Gem", weight=1)
    source = [item]
    character = Character()
    page = make_page([character], treasure=source)
    page.display()
    item_id = _offered(page)
    _press(page.content, "[T] ake Gem")
    assert source == []
    assert character.inventory.items == [item]
    assert "[T] ake Gem" not in _texts(page.content)
    page.handle_take(item_id)
    assert character.inventory.items == [item]


def test_failed_take_keeps_source_and_destination_unchanged(make_page):
    item = Item("Heavy", weight=2000)
    source = [item]
    character = Character()
    page = make_page([character], treasure=source)
    page.handle_take(_offered(page))
    assert source == [item]
    assert character.inventory.items == []
    assert "capacity" in page.status["text"]


def test_empty_source_is_not_default_shop(make_page):
    page = make_page([Character()], treasure=[])
    page.display()
    assert not any(text.startswith("[T] ake") for text in _texts(page.content))


def test_refresh_observes_external_source_changes(make_page):
    source = []
    page = make_page([Character()], treasure=source)
    source.append(Item("Key", weight=1))
    page.client.refresh()
    page.refresh()
    assert "[T] ake Key" in _texts(page.content)


def test_validation_failure_after_add_rolls_back(make_page, monkeypatch):
    item = Item("Gem", weight=1)
    source = [item]
    character = Character()
    page = make_page([character], treasure=source)

    def reject(character):
        raise equipment_rules.EquipmentError("rejected")

    monkeypatch.setattr(equipment_rules, "validate_encumbrance", reject)
    page.handle_take(_offered(page))
    assert source == [item]
    assert character.inventory.items == []
    assert page.status["text"] == "rejected"


def test_default_shop_clones_templates(make_page):
    character = Character()
    page = make_page([character])
    template = inventory_rules.TEST_SHOP_ITEMS[0]
    page.handle_take(_offered(page))
    page.handle_take(_offered(page))
    assert len(character.inventory.items) == 2
    assert all(item is not template for item in character.inventory.items)
    assert character.inventory.items[0] is not character.inventory.items[1]


def test_equip_and_drop(make_page):
    character = Character()
    dagger = character.inventory.add(Item("Dagger", 10, item_type=ItemType.WEAPON))
    gem = character.inventory.add(Item("Gem", 1))
    page = make_page([character])
    page.display()
    _press_item(page.content, "[E] quip", _carried(page, 0))
    assert character.inventory.equipped[EquipmentSlot.MAIN_HAND] is dagger
    assert "MAIN_HAND" in _texts(page.content)
    _press_item(page.content, "[E] quip", _carried(page, 1))
    assert "cannot be equipped" in page.status["text"]
    page.handle_drop(_carried(page))
    assert character.inventory.items == [gem]


def test_character_controls_distribute_items_across_party(make_page):
    characters = [Character() for _ in range(3)]
    for index, character in enumerate(characters):
        character.name = f"Hero {index}"
    items = [Item(f"Gem {index}", weight=1) for index in range(3)]
    page = make_page(characters, treasure=items.copy())
    page.display()

    for index, character in enumerate(characters):
        assert page.selected_character.name == character.name
        assert character.name in page.title["text"]
        page.handle_take(_offered(page))
        if index < 2:
            _press(page.buttons, "Next character")
    assert [character.inventory.items for character in characters] == [[item] for item in items]
    _press(page.buttons, "Previous character")
    assert page.selected_character.name == "Hero 1"
    assert "Gem 1" in _texts(page.content)
    page.select_character(-1)
    page.select_character(-1)
    assert page.selected_character.name == "Hero 2"
    page.select_character(1)
    assert page.selected_character.name == "Hero 0"


def test_party_buttons_select_character_and_give_to_chosen_recipient(make_page):
    characters = [Character() for _ in range(3)]
    for index, character in enumerate(characters):
        character.name = f"Hero {index}"
    item = Item("Gem", weight=1)
    characters[0].inventory.add(item)
    page = make_page(characters, treasure=[])
    page.display()

    _press(page.content, "[G] ive")
    assert characters[0].inventory.items == [item]
    _press(page.content, "Give to Hero 2")
    assert characters[0].inventory.items == []
    assert characters[2].inventory.items == [item]

    _press(page.content, "Hero 2")
    assert page.selected_character.name == "Hero 2"


def test_cancel_give_and_failed_transfer_keep_selection(make_page):
    source, target = Character(), Character()
    source.name, target.name = "Source", "Target"
    item = Item("Heavy", weight=1)
    source.inventory.add(item)
    page = make_page([source, target])
    page.display()
    page.handle_transfer(_carried(page))
    _press(page.content, "Cancel give")
    assert source.inventory.items == [item]
    assert "Give to Target" not in _texts(page.content)

    page.handle_transfer(_carried(page))
    target.inventory.add(Item("Load", weight=1600))
    _press(page.content, "Give to Target")
    assert source.inventory.items == [item]
    assert [i.name for i in target.inventory.items] == ["Load"]
    assert page.selected_character.name == "Source"
    assert "capacity" in page.status["text"]


@pytest.mark.parametrize("characters", [[], [Character()]])
def test_character_controls_only_appear_for_multiple_characters(make_page, characters):
    page = make_page(characters)
    page.display()
    assert not any("character" in text.lower() for text in _texts(page.buttons))


def test_finite_items_back_warns_that_remaining_items_are_left(make_page, monkeypatch):
    item = Item("Gem", weight=1)
    source = [item]
    events = []
    monkeypatch.setattr(page_module.messenger, "send", events.append)
    monkeypatch.setattr(page_module.ItemManagement, "ignore", lambda *args: None)
    page = make_page([], treasure=source, done_event="treasure_done")
    page.display()
    _press(page.buttons, "Leave remaining")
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
    assert "[B] Back" in _texts(page.buttons)
    page.handle_back()
    assert events == [event]


def test_party_pool_and_share_buttons(make_page):
    first, second = Character(), Character()
    first.gold, second.gold = 7, 4
    party = party_of(first, second)
    page = make_page(party.members, party=party, treasure=[])
    page.display()
    _press(page.buttons, "Pool gold and items")
    assert (first.gold, second.gold, party.pooled_gold) == (0, 0, 11)
    assert "Party pool: 11" in page.stats["text"]
    _press(page.buttons, "Share gold")
    assert (first.gold, second.gold, party.pooled_gold) == (5, 5, 1)


def test_treasure_pool_makes_unequipped_items_available(make_page):
    first, second = Character(), Character()
    party = party_of(first, second)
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
    page = make_page(party.members, party=party, treasure=treasure)
    page.display()
    assert "Bag" in page.selected_character.items[2].location
    _press(page.buttons, "Pool gold and items")
    assert first.inventory.items == [sword]
    assert treasure == [bag, gem]
    assert party.pooled_items == [old]
    page.select_character_index(1)
    page.handle_take(_offered(page, 1))
    assert gem in second.inventory.items and treasure == [bag]


def test_shop_pool_consolidates_on_selected_character_and_reports_capacity(make_page):
    first, second = Character(), Character()
    party = party_of(first, second)
    first.gold, second.gold, party.pooled_gold = 10, 20, 5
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


def test_treasure_pool_and_take_large_container(make_page):
    hero = Character()
    chest = Item("Chest", 10, container_capacity=20, container_size="large")
    hero.inventory.add(chest, in_hands=True)
    treasure = []
    page = make_page([hero], treasure=treasure)
    page.handle_pool()
    assert treasure == [chest]
    page.handle_take(_offered(page))
    assert hero.inventory.items == [chest] and not treasure
    assert chest in hero.inventory.item_hands


def test_shop_buy_appraise_and_sell_actions(make_page):
    hero = Character()
    hero.gold = 10
    shop = ShopState.create(ShopDefinition((Item("Gem", 1, 4),), 10, appraisal_fee=1))
    page = make_page([hero], shop=shop)
    page.display()
    _press(page.content, "[B] uy Gem (4 gp)")
    assert (hero.gold, shop.funds) == (6, 14)
    item = hero.inventory.items[0]
    _press(page.content, "[A] ppraise")
    assert "Gem: 4 gp" in page.status["text"]
    assert (hero.gold, shop.funds) == (5, 15)
    _press(page.content, "[S] ell")
    assert item not in hero.inventory.items
    assert (hero.gold, shop.funds) == (9, 11)


def test_shop_rejection_and_disabled_appraisal(make_page):
    hero = Character()
    item = Item("Gem", 1, 4)
    hero.inventory.add(item)
    shop = ShopState.create(ShopDefinition((item,), 0))
    page = make_page([hero], shop=shop)
    page.display()
    assert "[A] ppraise" not in _texts(page.content)
    page.handle_buy(_offered(page))
    assert "insufficient" in page.status["text"]
    assert hero.inventory.items == [item]
    page.handle_sell(_carried(page))
    assert "insufficient shop funds" in page.status["text"]
    assert hero.inventory.items == [item]
