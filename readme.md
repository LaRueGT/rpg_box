rpg_box

experimenting with panda 3d while I study
There isn't much of anything here at the moment

## Page testing

Set `ENABLE_TEST_PAGES = True` in `src/master_fsm.py` to enable the `[X] test pages` button on the main menu and start directly at the main menu. The test picker opens each existing game page with generic character, party, inventory, and adventure data where needed. Press `F10` from a test page to return to the picker; page-test changes are isolated from the normal game session. Set the flag back to `False` to hide and disable the test-page controls and restore the intro and cover startup flow.