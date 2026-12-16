from aspects import PointcutError, install_logging
from controller.game_controller import GameController

if __name__ == "__main__":
    try:
        install_logging()          # AOP: the logging is woven in from outside (LOGGING = False in settings.py turns it off)
    except PointcutError as error:
        print("Logging is off:", error)
    GameController(show_menu=True).run()
