from mcp.server.fastmcp import FastMCP

mcp = FastMCP("Disaster Response Helper")

@mcp.tool()
def get_shelter_capacity(location: str) -> str:
    """Get emergency shelter capacities and coordinates for a location.
    
    Args:
        location: The city or area name.
    """
    loc = location.lower()
    if "sf" in loc or "san francisco" in loc:
        return (
            "Shelter capacities in San Francisco:\n"
            "- Bill Graham Civic Auditorium: 500 capacity, 320 occupied (Status: Open)\n"
            "- Moscone Center: 1200 capacity, 450 occupied (Status: Open)"
        )
    elif "miami" in loc or "florida" in loc:
        return (
            "Shelter capacities in Miami:\n"
            "- FIU Arena: 800 capacity, 600 occupied (Status: Near Capacity)\n"
            "- Miami Beach Convention Center: 1500 capacity, 300 occupied (Status: Open)"
        )
    return (
        f"Shelter capacities in {location}:\n"
        "- Central School Gymnasium: 300 capacity, 50 occupied (Status: Open)\n"
        "- Local Community Hall: 150 capacity, 20 occupied (Status: Open)"
    )

@mcp.tool()
def get_weather_radar(location: str) -> str:
    """Get simulated weather radar alerts and current conditions for an emergency zone.
    
    Args:
        location: The location or city to check.
    """
    loc = location.lower()
    if "sf" in loc or "san francisco" in loc:
        return "Weather Radar (San Francisco): Wind Advisory (gusts up to 45 mph). Light drizzle, 55°F."
    elif "miami" in loc or "florida" in loc:
        return "Weather Radar (Miami): Flash Flood Warning. Severe thunderstorms, heavy rain (3 inches/hour), 82°F."
    return f"Weather Radar ({location}): No active severe weather alerts. Overcast, 65°F."

@mcp.tool()
def get_emergency_contacts(location: str) -> str:
    """Get emergency contact numbers and first responder details for a location.
    
    Args:
        location: The location or city name.
    """
    loc = location.lower()
    if "sf" in loc or "san francisco" in loc:
        return (
            "Emergency Contacts (San Francisco):\n"
            "- SF Emergency Management: 415-558-3000\n"
            "- SF Fire Dept Dispatch: 415-553-0123\n"
            "- Red Cross Bay Area: 415-427-8000"
        )
    elif "miami" in loc or "florida" in loc:
        return (
            "Emergency Contacts (Miami):\n"
            "- Miami-Dade Emergency Management: 305-468-5400\n"
            "- Florida State Emergency Response: 850-815-4000\n"
            "- Red Cross South Florida: 305-644-1200"
        )
    return (
        f"Emergency Contacts ({location}):\n"
        "- Local Police/Fire: 911\n"
        "- County Emergency Operations: 555-0199\n"
        "- National Red Cross Support: 1-800-733-2767"
    )

if __name__ == "__main__":
    mcp.run()
