"""CONTROLLER: reads the keyboard and the mouse, updates the model, asks the view to draw.

Main loop: input -> update the model -> draw the view.
Three states: the MENU, the GAME and the TUTORIAL.
Two separate games exist: the CAMPAIGN (PLAY: one world, harder levels) and the EXTREME level
(EXTREME button: one level, played alone). Each one has its own board.
The TUTORIAL (TUTORIAL button) plays the scenario stored in data/tutorial.json: it is read when the
game starts and runs on its own board, as a demo or as practice."""
import pygame
from model.game_board import GameBoard
from model.tutorial import ScenarioError, TutorialRunner, load_scenario
from model.worlds import SUMMONABLE
from view.game_view import GameView
import settings as cfg

# monsters on demand: the key asks the board for a type by name, the board asks its world
SUMMON_KEYS = {pygame.K_7 + i: name for i, name in enumerate(SUMMONABLE)}


class GameController:
    def __init__(self, show_menu=False, board=None, view=None):
        self.view = view or GameView()
        self.campaign = board or GameBoard.campaign()   # the built-in worlds + the levels of data/levels/
        self.board = self.campaign                    # the game being played (campaign or Extreme)
        self.clock = pygame.time.Clock()
        self.dt = 0.0
        # the tests create GameController() without the menu: it starts playing directly
        self.show_menu = show_menu
        self.state = "menu" if show_menu else "playing"
        self.menu_world = self.campaign.start_world % len(self.campaign.worlds)
        self.world_changed = False
        self.view.show_world(self.campaign.worlds[self.menu_world])
        self.tutorial = None                          # the runner of the tutorial, while it plays
        try:
            self.scenario = load_scenario()           # the tutorial file is read when the game starts
            self.scenario_error = None
        except ScenarioError as error:
            self.scenario, self.scenario_error = None, str(error)

    # ------------------------------------------------------------------ menu
    def _menu_message(self):
        """A short message for the menu when a file could not be used (tutorial or level file)."""
        problems = [self.scenario_error] if self.scenario_error else []
        problems += list(getattr(self.campaign, "level_problems", []))
        if not problems:
            return None
        text = problems[0] + (" (+%d more)" % (len(problems) - 1) if len(problems) > 1 else "")
        return text[:105]

    def change_world(self):
        """Pick the next world where the campaign starts (only possible in the menu)."""
        self.menu_world = (self.menu_world + 1) % len(self.campaign.worlds)
        self.world_changed = True
        self.view.show_world(self.campaign.worlds[self.menu_world])

    def open_menu(self):
        self.state = "menu"
        self.tutorial = None
        self.menu_world = self.campaign.start_world % len(self.campaign.worlds)
        self.world_changed = False
        self.view.show_world(self.campaign.worlds[self.menu_world])

    def start_game(self):
        """PLAY: the campaign (it goes on where it stopped, or restarts in the chosen world)."""
        if self.world_changed:
            self.campaign.start_world = self.menu_world
            self.campaign.reset()
            self.world_changed = False
        self.board = self.campaign
        self.tutorial = None
        self.state = "playing"

    def start_extreme(self):
        """EXTREME: a fresh game of the Extreme level, played alone."""
        self.board = GameBoard.extreme()
        self.tutorial = None
        self.state = "playing"

    def start_tutorial(self):
        """TUTORIAL: the scenario read from the file plays as a demo on its own board."""
        if self.scenario is None:                     # the file is missing or wrong: the menu says why
            return
        self.tutorial = TutorialRunner(self.scenario, GameBoard.tutorial(), "demo")
        self.state = "tutorial"

    def handle_menu_event(self, event):
        """Returns False when the player wants to quit."""
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return False
            if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                self.start_game()
            elif event.key == pygame.K_t:
                self.change_world()
            elif event.key == pygame.K_e:
                self.start_extreme()
            elif event.key == pygame.K_h:
                self.start_tutorial()
        action = self.view.menu_button_at(event)
        if action == "play":
            self.start_game()
        elif action == "world":
            self.change_world()
        elif action == "extreme":
            self.start_extreme()
        elif action == "tutorial":
            self.start_tutorial()
        elif action == "quit":
            return False
        return True

    # ----------------------------------------------------------------- input
    def handle_input(self):
        """Returns False when the game must stop."""
        before = self.state
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            if self.state == "menu":
                if not self.handle_menu_event(event):
                    return False
            elif self.state == "tutorial":
                self.handle_tutorial_event(event)
            elif not self.handle_play_event(event):
                return False
        if before == "playing" and self.state == "playing" and not self.board.game_over:
            self._control_player()
        return True

    def handle_play_event(self, event):
        """The keys of a game. Returns False when the player leaves (Esc, when there is no menu)."""
        if event.type != pygame.KEYDOWN:
            return True
        if event.key == pygame.K_ESCAPE:
            if not self.show_menu:
                return False
            self.open_menu()                                     # Esc = back to the menu
            return True
        if event.key == pygame.K_r and self.board.game_over:
            self.board.reset()
        self._weapon_keys(event, self.board)
        if event.key in SUMMON_KEYS and not self.board.game_over:
            self.board.spawn_on_demand(SUMMON_KEYS[event.key])
        return True

    def handle_tutorial_event(self, event):
        """Enter: next step (or start playing at the end). P: demo <-> practice. Esc: leave."""
        runner = self.tutorial
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_ESCAPE:
            self.open_menu()
        elif event.key == pygame.K_RETURN:
            if runner.finished:
                self.start_game()
            else:
                runner.next_step()
        elif event.key == pygame.K_p and not runner.finished:
            runner.set_mode("practice" if runner.mode == "demo" else "demo")
        elif runner.mode == "practice":
            self._weapon_keys(event, runner.board)               # in practice the player uses the keys

    @staticmethod
    def _weapon_keys(event, board):
        board.player.select_weapon(event.key - pygame.K_1)       # keys 1, 2, 3...
        if event.key == pygame.K_f:
            board.player.next_firing()                           # F = the next way of shooting

    # ------------------------------------------------------- what moves the player
    def _keyboard_controls(self):
        """What the keyboard and the mouse say right now: where to move, where to aim, whether to fire."""
        keys = pygame.key.get_pressed()
        move = pygame.Vector2(
            (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (keys[pygame.K_LEFT] or keys[pygame.K_a]),
            (keys[pygame.K_DOWN] or keys[pygame.K_s]) - (keys[pygame.K_UP] or keys[pygame.K_w]))
        fire = bool(pygame.mouse.get_pressed()[0] or keys[pygame.K_SPACE])
        return move, pygame.mouse.get_pos(), fire

    def _apply_controls(self, board, move, aim, fire):
        """The same for the keyboard and for the tutorial script: move, aim, fire."""
        board.player.move(move, self.dt, board.width, board.height)
        if aim is not None:
            board.player.aim(aim)
        if fire:
            before = len(board.bullets)
            board.fire()
            if len(board.bullets) > before:                      # a bullet was really fired
                self.view.play_sound("shoot")

    def _control_player(self):
        self._apply_controls(self.board, *self._keyboard_controls())

    def update_tutorial(self):
        runner = self.tutorial
        runner.update(self.dt)                                   # the script decides what it 'presses'...
        if runner.mode == "demo":
            controls = runner.controls
            self._apply_controls(runner.board, controls.move, controls.aim, controls.fire)
        else:                                                    # ...or the player does it (practice)
            self._apply_controls(runner.board, *self._keyboard_controls())
        runner.board.update(self.dt)

    # ------------------------------------------------------------------ loop
    def run(self, max_frames=None):
        """Main loop (max_frames is used by the tests)."""
        frames, running = 0, True
        while running and (max_frames is None or frames < max_frames):
            self.dt = self.clock.tick(cfg.FPS) / 1000.0
            running = self.handle_input()
            if self.state == "playing":
                was_over = self.board.game_over
                self.board.update(self.dt)
                if self.board.game_over and not was_over:
                    self.view.play_sound("game_over")
                self.view.draw_game(self.board)
            elif self.state == "tutorial":
                self.update_tutorial()
                self.view.draw_game(self.tutorial.board, tutorial=self.tutorial)
            else:
                self.view.draw_menu(self._menu_message())
            frames += 1
        self.view.close()
