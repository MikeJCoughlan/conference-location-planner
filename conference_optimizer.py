#!/usr/bin/env python3
"""
Conference Venue Optimizer

Calculates the optimal city for a conference based on minimizing total CO2 emissions
from attendee flights, using distance-based emission rates.

Uses airport hub data from reduced_flights.mat (374 hub airports worldwide).

Emission rates (kg CO2e per person per km):
- Short haul (<1500 km): 0.20
- Long haul (1500-8000 km): 0.25  
- Super long haul (>8000 km): 0.30
"""

import argparse
import csv
import math
import os
import sys
from dataclasses import dataclass

import scipy.io


# Global airport data loaded from mat file
AIRPORTS = {}  # code -> (name, lat, lon)
HUB_CODES = []  # List of hub airport codes


def load_airport_data():
    """Load airport data from reduced_flights.mat"""
    global AIRPORTS, HUB_CODES
    
    mat_path = os.path.join(os.path.dirname(__file__), 'reduced_flights.mat')
    
    if not os.path.exists(mat_path):
        print(f"Error: Cannot find {mat_path}")
        sys.exit(1)
    
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        data = scipy.io.loadmat(mat_path)
    
    # Load all airports with their coordinates
    for i in range(len(data['code'])):
        try:
            code_arr = data['code'][i][0]
            code = str(code_arr[0]) if code_arr.size > 0 else None
            name_arr = data['name'][i][0]
            name = str(name_arr[0]) if name_arr.size > 0 else None
            coord = data['coordinates'][i][0]  # shape (2, 1)
            
            if code and coord.size >= 2:
                lat = float(coord[0].item() if hasattr(coord[0], 'item') else coord[0])
                lon = float(coord[1].item() if hasattr(coord[1], 'item') else coord[1])
                AIRPORTS[code.upper()] = (name, lat, lon)
        except (IndexError, TypeError):
            continue
    
    # Load hub codes and coordinates (these are the major airports)
    for i in range(len(data['code_hub'])):
        try:
            code_arr = data['code_hub'][i][0]
            code = str(code_arr[0]) if code_arr.size > 0 else None
            if code:
                code = code.upper()
                HUB_CODES.append(code)
                # Update coordinates from Hub_coords which are more reliable
                coord = data['Hub_coords'][i]
                if code in AIRPORTS:
                    name = AIRPORTS[code][0]
                else:
                    name = code
                lat = float(coord[0].item() if hasattr(coord[0], 'item') else coord[0])
                lon = float(coord[1].item() if hasattr(coord[1], 'item') else coord[1])
                AIRPORTS[code] = (name, lat, lon)
        except (IndexError, TypeError):
            continue
    
    print(f"Loaded {len(AIRPORTS)} airports ({len(HUB_CODES)} hubs)")


@dataclass
class AttendeeGroup:
    code: str
    name: str
    attendees: int
    lat: float
    lon: float


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in km using Haversine formula."""
    R = 6371  # Earth's radius in km
    
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    delta_lat = math.radians(lat2 - lat1)
    delta_lon = math.radians(lon2 - lon1)
    
    a = math.sin(delta_lat / 2) ** 2 + \
        math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(delta_lon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    
    return R * c


def calculate_emissions(distance_km: float) -> float:
    """Calculate CO2e emissions based on distance bands."""
    if distance_km < 1500:
        return distance_km * 0.20  # Short haul
    elif distance_km <= 8000:
        return distance_km * 0.25  # Long haul
    else:
        return distance_km * 0.30  # Super long haul


def find_airport(code_or_name: str) -> tuple[str, str, float, float] | None:
    """Look up airport by code or partial name match."""
    code_or_name = code_or_name.strip().upper()
    
    # Try exact code match first
    if code_or_name in AIRPORTS:
        name, lat, lon = AIRPORTS[code_or_name]
        return (code_or_name, name, lat, lon)
    
    # Try partial name match
    code_or_name_lower = code_or_name.lower()
    for code, (name, lat, lon) in AIRPORTS.items():
        if name and code_or_name_lower in name.lower():
            return (code, name, lat, lon)
    
    return None


def load_attendees(csv_path: str) -> list[AttendeeGroup]:
    """Load attendee data from CSV file."""
    attendees = []
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
        # Find relevant columns
        fieldnames_lower = {fn.lower().strip(): fn for fn in reader.fieldnames}
        
        airport_col = None
        attendees_col = None
        
        for key, orig in fieldnames_lower.items():
            if key in ('airport', 'code', 'origin', 'city', 'name', 'location', 'iata'):
                airport_col = orig
            elif key in ('attendees', 'count', 'number', 'people', 'n', 'passengers'):
                attendees_col = orig
        
        if not airport_col or not attendees_col:
            print(f"Error: CSV must have airport/city and attendee count columns.")
            print(f"Found columns: {reader.fieldnames}")
            print("Expected: airport/code/city column + attendees/count column")
            sys.exit(1)
        
        for row in reader:
            airport_input = row[airport_col].strip()
            count = int(row[attendees_col])
            
            result = find_airport(airport_input)
            if result is None:
                print(f"Warning: Unknown airport '{airport_input}' - skipping")
                continue
            
            code, name, lat, lon = result
            attendees.append(AttendeeGroup(
                code=code,
                name=name,
                attendees=count,
                lat=lat,
                lon=lon
            ))
    
    return attendees


def calculate_venue_emissions(
    venue_lat: float, 
    venue_lon: float, 
    attendees: list[AttendeeGroup]
) -> float:
    """Calculate total emissions for all attendees traveling to a venue."""
    total = 0.0
    
    for group in attendees:
        distance = haversine_distance(group.lat, group.lon, venue_lat, venue_lon)
        # Round trip emissions
        emissions_per_person = calculate_emissions(distance) * 2
        total += emissions_per_person * group.attendees
    
    return total


def find_optimal_venue(
    attendees: list[AttendeeGroup], 
    candidate_codes: list[str] | None = None,
    hubs_only: bool = True
) -> tuple[str, str, float, list[tuple[str, str, float]]]:
    """
    Find the optimal conference venue.
    
    Returns: (best_code, best_name, best_emissions, all_results)
    """
    if candidate_codes is None:
        # Use hub airports as candidates (major airports with many connections)
        candidate_codes = HUB_CODES if hubs_only else list(AIRPORTS.keys())
    
    results = []
    
    for code in candidate_codes:
        code = code.upper()
        if code not in AIRPORTS:
            continue
        
        name, lat, lon = AIRPORTS[code]
        emissions = calculate_venue_emissions(lat, lon, attendees)
        results.append((code, name, emissions))
    
    results.sort(key=lambda x: x[2])
    
    if not results:
        return None, None, 0, []
    
    return results[0][0], results[0][1], results[0][2], results


def main():
    parser = argparse.ArgumentParser(
        description='Find the optimal conference venue to minimize flight emissions.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
Example CSV format (using IATA airport codes):
    airport,attendees
    LHR,15
    JFK,8
    NRT,5

Or using airport/city names:
    city,attendees
    Heathrow,15
    Kennedy,8
    Tokyo,5

Emission rates (kg CO2e per person per km):
    Short haul (<1500 km):      0.20
    Long haul (1500-8000 km):   0.25
    Super long haul (>8000 km): 0.30
        '''
    )
    
    parser.add_argument(
        'csv_file',
        nargs='?',
        help='CSV file with origin airports and attendee counts'
    )
    
    parser.add_argument(
        '-c', '--candidates',
        nargs='+',
        help='Candidate venue airport codes (default: all hub airports)'
    )
    
    parser.add_argument(
        '-n', '--top',
        type=int,
        default=10,
        help='Show top N venues (default: 10)'
    )
    
    parser.add_argument(
        '--all-airports',
        action='store_true',
        help='Consider all airports, not just hubs'
    )
    
    parser.add_argument(
        '--list-hubs',
        action='store_true',
        help='List all hub airports and exit'
    )
    
    parser.add_argument(
        '--search',
        type=str,
        help='Search for an airport by code or name'
    )
    
    args = parser.parse_args()
    
    # Load airport data
    load_airport_data()
    
    if args.list_hubs:
        print(f"\nHub airports ({len(HUB_CODES)} total):\n")
        for code in sorted(HUB_CODES):
            name, lat, lon = AIRPORTS[code]
            print(f"  {code:5} {name[:50] if name else 'N/A':50} ({lat:7.2f}, {lon:8.2f})")
        return
    
    if args.search:
        query = args.search.lower()
        print(f"\nSearching for '{args.search}':\n")
        found = 0
        for code, (name, lat, lon) in sorted(AIRPORTS.items()):
            if query in code.lower() or (name and query in name.lower()):
                hub_marker = " [HUB]" if code in HUB_CODES else ""
                print(f"  {code:5} {name[:50] if name else 'N/A':50}{hub_marker}")
                found += 1
                if found >= 20:
                    print("  ... (showing first 20 matches)")
                    break
        if found == 0:
            print("  No airports found")
        return
    
    if not args.csv_file:
        parser.print_help()
        return
    
    # Load attendees
    print(f"\nLoading attendees from: {args.csv_file}\n")
    attendees = load_attendees(args.csv_file)
    
    if not attendees:
        print("Error: No valid attendee data found")
        sys.exit(1)
    
    # Display input summary
    print("Attendee origins:")
    total_attendees = 0
    for group in attendees:
        short_name = group.name[:35] + "..." if group.name and len(group.name) > 35 else group.name
        print(f"  {group.code:5} {short_name or 'N/A':40} {group.attendees:4} people")
        total_attendees += group.attendees
    print(f"  {'':5} {'TOTAL':40} {total_attendees:4} people\n")
    
    # Find optimal venue
    candidates = args.candidates
    hubs_only = not args.all_airports
    best_code, best_name, best_emissions, all_results = find_optimal_venue(
        attendees, candidates, hubs_only
    )
    
    if not best_code:
        print("Error: No valid venue candidates found")
        sys.exit(1)
    
    # Display results
    scope = "all airports" if args.all_airports else "hub airports"
    print(f"Top {min(args.top, len(all_results))} venue options from {scope}:\n")
    print(f"  {'Rank':<5} {'Code':<6} {'Airport':<40} {'kg CO2e':>12} {'Per Person':>10}")
    print(f"  {'-'*5} {'-'*6} {'-'*40} {'-'*12} {'-'*10}")
    
    for i, (code, name, emissions) in enumerate(all_results[:args.top], 1):
        per_person = emissions / total_attendees if total_attendees > 0 else 0
        short_name = name[:37] + "..." if name and len(name) > 37 else (name or "N/A")
        marker = " ← BEST" if i == 1 else ""
        print(f"  {i:<5} {code:<6} {short_name:<40} {emissions:>12,.0f} {per_person:>10,.0f}{marker}")
    
    print(f"\n✓ Recommended venue: {best_code} - {best_name}")
    print(f"  Total emissions: {best_emissions:,.0f} kg CO2e ({best_emissions/1000:,.1f} tonnes)")


if __name__ == '__main__':
    main()
