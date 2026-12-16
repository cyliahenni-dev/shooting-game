# Space Defender - Shooting Game (Pygame)

* `tp1/` : TP1, original single-file prototype. Run: `python tp1/game.py`
* `tp2/` : TP2, OOP structure (GameObject, Player, Monster, Bullet, Reward, GameBoard, Game) with tests.
* `tp3/` : TP3, SOLID refactoring: SRP (Health/HealthBar), OCP (monster types and Spawner), LSP (all monsters usable as Monster), ISP (small ability interfaces), DIP (DamageStrategy).
* `tp4/` : TP4, MVC architecture: `model/` (game rules), `view/` (drawing, themes, sounds), `controller/` (input and main loop), with image and sound assets for three themes (desert, forest, space).
* `tp5/` : TP5, creational design patterns on top of the MVC game: Factory Method (monster factories), Abstract Factory (worlds: forest, desert, space), Builder (the Extreme level), with the matching tests.
* `tp6/` : TP6, behavioural and structural patterns: Strategy (firing methods: single, burst, rapid, circular), Decorator (temporary abilities: shield, speed, power), Composite (the player and its copies used as one player or as separate players), with the matching tests.
* `tp7/` : TP7, Command pattern (an interactive tutorial read from `data/tutorial.json`, with a demo mode and a practice mode) and levels described by JSON files in `data/levels/` (the Builder reads a file: adding a level needs no code change; example levels Dragon Canyon and Haunted Woods with a new haunted theme), with the matching tests.
* `tp8/` : TP8, aspect-oriented programming (AOP): a small weaver (`aspects/weaver.py`) adds logging to the game from outside (`aspects/game_logging.py`), without a single logging line in `model/`, `view/` or `controller/`. The log is written to `logs/monster_defender.log` and `python summarize_log.py` counts what happened in a game. With the matching tests.

For TP2 to TP8: `cd tp2` (or tp3 ... tp8), then `pip install -r requirements.txt`, `python main.py` to play and `pytest` to run the tests.