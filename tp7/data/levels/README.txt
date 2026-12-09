HOW TO ADD A LEVEL
==================
1. Copy _template.json to a new name, for example my_level.json (the name must end with .json
   and must NOT start with an underscore: files that start with _ are ignored).
2. Edit it (see below). No program file has to be changed.
3. Check it:      python3 check_levels.py
4. Start the game. Your level is a new world in the menu: press the World button (or T) until its
   title appears, then PLAY. If a file has a mistake, the menu shows a message and the file is skipped.

WHAT THE FILE CONTAINS
======================
title      the name of the level (shown in the menu and in the LEVEL banner)
theme      the look: the name of a folder in assets/themes/  (forest, desert, space, extreme, haunted)
           To give a level a NEW look, add a folder assets/themes/<name>/ with the same
           sub-folders as the others (player, monsters, bullets, rewards, backgrounds, sounds).
           A theme that does not exist shows plain shapes instead of pictures.
pace       optional, 0.2 to 3.0 (default 1.0): the waves of monsters come faster when it is smaller

monsters.types    optional: NEW kinds of monsters, defined here. Each one has:
                    name        its name, used in waves and placed (lowercase letters, digits and _)
                    like        the built-in monster it behaves like (normal, fast, flying, strong,
                                immobile, zombie, dragon or robot)
                  and, all optional, to change it:
                    health (1-5000)   speed (0-600)   attack (0-200)   radius (6-60)   score (1-1000)
                    resists / weak_to   lists of weapon types: bullet, fire, laser
                                        (a resisted weapon does half the damage, a weakness does double;
                                         these lists replace the rules of the monster it is like)
                    max_alive           the most of this monster that can live at the same time
                    shoot_delay         seconds between two shots (only for immobile, dragon and robot)
                    sprite              the name of its picture: assets/themes/<theme>/monsters/<sprite>.png
                                        (by default it uses the picture of the monster it is like)

monsters.waves    the monsters that keep coming. Each one has:
                    type     a built-in monster (normal, fast, flying, strong, immobile, zombie, dragon,
                             robot) or one of the monsters defined in monsters.types
                    weight   optional (default 1): the higher, the more often it comes
                    from     optional (default 0): the score from which it can appear
                  At least one type must have "from": 0 and no limit
                  (normal, fast, flying, strong or zombie).
monsters.placed   optional: monsters waiting at their places when the level starts.
                  Each one has: type, x, y   (x and y are between 0 and 1: 0.5, 0.5 is the middle)

weapons           1 to 3 weapons (keys 1, 2, 3). Each one has:
                    name, type (bullet, fire or laser), damage (1 to 500), delay (0.03 to 5 seconds)
                  The type is what the monsters react to: flying monsters resist bullet, strong
                  monsters are weak to fire, dragons resist fire, robots are weak to laser.

rewards.types     what the dead monsters drop. Each one has:
                    name, type (points or health), value (1 to 1000)
rewards.placed    optional: rewards lying on the map at the start. Each one has:
                    reward (the name of one of the types above), x, y
