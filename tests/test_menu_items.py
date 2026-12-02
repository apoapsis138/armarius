"""The More and New menus' registry names only actions the core can run:
menu handlers are looked up by name, so a renamed one would only fail when
someone picked the entry."""

from ars_magica_manager.forms import menu as menu_forms
from ars_magica_manager.forms import more


def test_the_registry_names_only_actions_the_core_can_run():
    assert set(more.REFRESH) <= set(menu_forms._COMMANDS)
    on_menus = {item.action for item in more.MORE_MENU + more.NEW_MENU}
    assert set(more.REFRESH) <= on_menus
