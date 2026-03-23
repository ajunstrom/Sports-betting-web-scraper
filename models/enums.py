from enum import Enum


class Sport(str, Enum):
    NFL = "nfl"
    MLB = "mlb"
    NHL = "nhl"


class ProjectionSource(str, Enum):
    FANTASYPROS = "fantasypros"
    ROTOWIRE = "rotowire"
    ETR = "etr"                        # Establish the Run
    FOUR_FOR_FOUR = "four_for_four"    # 4for4
    FANTASYLABS = "fantasylabs"
    DOBBERHOCKEY = "dobberhockey"
    ROTOGRINDERS = "rotogrinders"


class MarketType(str, Enum):
    H2H = "h2h"                  # moneyline
    SPREADS = "spreads"
    TOTALS = "totals"
    PLAYER_PROPS = "player_props"


# Position strings by sport
NFL_POSITIONS = ["QB", "RB", "WR", "TE", "K", "DST"]
MLB_POSITIONS = ["Hitter", "SP", "RP"]
NHL_POSITIONS = ["Skater", "Goalie"]

# The Odds API sport keys
SPORT_KEYS = {
    Sport.NFL: "americanfootball_nfl",
    Sport.MLB: "baseball_mlb",
    Sport.NHL: "icehockey_nhl",
}
