from types import SimpleNamespace

import pytest

from model.character import Character
from model.inventory import Inventory
from model.item import Item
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

    def setPos(self, *args):
        pass

    def clear_items(self):
        self.children.clear()

    def addItem(self, item):
        pass


@pytest.fixture
def make_page(monkeypatch):
    monkeypatch.setattr(page_module, "DirectButton", Widget)
    monkeypatch.setattr(page_module, "DirectLabel", Widget)
    monkeypatch.setattr(page_module.ItemManagement, "accept", lambda *args: None)
    ui = SimpleNamespace(
        PANEL=None, BUTTON=1, SMALL=1, label_font=None,
        make_grid_paper_page=lambda *args: Widget(),
        make_content_frame=lambda **kwargs: Widget(),
        make_button_row=lambda **kwargs: Widget(),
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