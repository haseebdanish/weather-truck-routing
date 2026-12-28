# The risk rules from the assessment, and how routes are ranked.

LOW = 0
MODERATE = 1
HIGH = 2
SEVERE = 3
NO_TRAVEL = 4

# Where Moderate, High, Severe and No Travel start.
WIND_LIMITS = [25, 35, 45, 55]  # mph
RAIN_LIMITS = [0.10, 0.25, 0.50, 1.00]  # inches per hour
SNOW_LIMITS = [0.5, 1.0, 2.0, 3.0]  # inches per hour


def wind_level(mph, load_lb):
    if mph >= 55:
        return NO_TRAVEL
    if mph >= 45:
        # 45-54 mph is too dangerous with more than 30,000 lb
        if load_lb > 30000:
            return NO_TRAVEL
        return SEVERE
    if mph >= 35:
        # 35-44 mph goes up one level with more than 40,000 lb
        if load_lb > 40000:
            return SEVERE
        return HIGH
    if mph >= 25:
        return MODERATE
    return LOW


# The assessment says "over 1.00" for rain and "over 3" for snow,
# so the first check in the next two functions is > and not >=.


def rain_level(inches):
    if inches > 1.00:
        return NO_TRAVEL
    if inches >= 0.50:
        return SEVERE
    if inches >= 0.25:
        return HIGH
    if inches >= 0.10:
        return MODERATE
    return LOW


def snow_level(inches):
    if inches > 3.0:
        return NO_TRAVEL
    if inches >= 2.0:
        return SEVERE
    if inches >= 1.0:
        return HIGH
    if inches >= 0.5:
        return MODERATE
    return LOW


def assess(weather, load_lb):
    """Return the risk level and what caused it. The worst condition decides."""
    level = wind_level(weather["wind"], load_lb)
    cause = "wind"

    rain = rain_level(weather["rain"])
    if rain > level:
        level = rain
        cause = "rain"

    snow = snow_level(weather["snow"])
    if snow > level:
        level = snow
        cause = "snow"

    if level == LOW:
        cause = None
    return level, cause


def add_fraction(level, value, limits):
    """Turn a level into a decimal, e.g. 30 mph is halfway through Moderate so it gives 1.5."""
    if level == NO_TRAVEL:
        return NO_TRAVEL

    start = 0
    if level > LOW:
        start = limits[level - 1]
    end = limits[level]

    fraction = (value - start) / (end - start)
    # stay below the next level
    return level + min(fraction, 0.99)


def score(weather, load_lb):
    """Risk as a decimal from 0 to 4, so the heatmap colours change smoothly."""
    wind = weather["wind"]
    rain = weather["rain"]
    snow = weather["snow"]

    # The load is left out here (0 lb) because the limits above are the plain wind limits.
    wind_score = add_fraction(wind_level(wind, 0), wind, WIND_LIMITS)
    rain_score = add_fraction(rain_level(rain), rain, RAIN_LIMITS)
    snow_score = add_fraction(snow_level(snow), snow, SNOW_LIMITS)

    # The first value makes sure the load rules still count.
    return max(wind_level(wind, load_lb), wind_score, rain_score, snow_score)


def summarize(checkpoints):
    """Add up the miles at each level and work out the average risk."""
    miles_by_level = [0, 0, 0, 0, 0]
    total_miles = 0
    total_risk = 0

    for checkpoint in checkpoints:
        level = checkpoint["level"]
        miles = checkpoint["miles_covered"]
        miles_by_level[level] += miles
        total_miles += miles
        total_risk += level * miles

    return {"miles_by_level": miles_by_level, "average_risk": total_risk / total_miles}


def ranking_key(route):
    """Used to sort the routes. Python compares the first values, then the second ones
    if those are equal, and so on. The smallest comes first.

    The numbers are rounded so that a tiny difference in risk does not beat
    a route that is hours faster.
    """
    miles = route["miles_by_level"]
    return (
        round(miles[NO_TRAVEL]),
        round(miles[SEVERE]),
        round(miles[HIGH]),
        round(route["average_risk"], 1),
        route["duration_s"],
    )


def explain(ranked_routes):
    """One sentence saying why the first route was picked."""
    best = ranked_routes[0]
    if round(best["miles_by_level"][NO_TRAVEL]) > 0:
        return "Every route crosses No Travel conditions. Do not depart at this time; try a later departure."
    if len(ranked_routes) == 1:
        return "Only one distinct route was found."

    second = ranked_routes[1]
    second_name = "Route " + second["id"]
    best_no_travel, best_severe, best_high, best_risk, best_time = ranking_key(best)
    no_travel, severe, high, risk, time = ranking_key(second)

    if best_no_travel != no_travel:
        return f"{best_no_travel} No Travel miles, against {no_travel} on {second_name}."
    if best_severe != severe:
        return f"{best_severe} Severe miles, against {severe} on {second_name}."
    if best_high != high:
        return f"{best_high} High miles, against {high} on {second_name}."
    if best_risk != risk:
        return f"Lower average risk than {second_name} ({best_risk} against {risk}), with equal Severe and High miles."

    minutes = round((time - best_time) / 60)
    if minutes < 1:
        return f"Matches {second_name} on weather risk and travel time."
    return f"Same weather risk as {second_name}, and {minutes} min faster."
