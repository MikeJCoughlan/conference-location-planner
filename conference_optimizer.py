#!/usr/bin/env python3
"""
Conference Venue Optimizer

Calculates the optimal city for a conference based on minimizing total CO2 emissions
from attendee flights, using distance-based emission rates and real flight routes.

Uses Dijkstra's algorithm on the flight network to find shortest paths along
actual flight connections (374 hub airports, 16,434 routes).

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

import numpy as np
import scipy.io
import scipy.sparse.csgraph as csgraph


# Global data loaded from mat file
AIRPORTS = {}  # code -> (name, lat, lon)
HUB_CODES = []  # List of hub airport codes
HUB_INDEX = {}  # code -> index in adjacency matrix
HUB_COORDS = None  # numpy array of hub coordinates
A_HUB = None  # Adjacency matrix (sparse)
EMISSION_MATRIX = None  # Precomputed emission distances between hubs


def load_airport_data():
    """Load airport data and flight network from reduced_flights.mat"""
    global AIRPORTS, HUB_CODES, HUB_INDEX, HUB_COORDS, A_HUB, EMISSION_MATRIX
    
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
            coord = data['coordinates'][i][0]
            
            if code and coord.size >= 2:
                lat = float(coord[0].item() if hasattr(coord[0], 'item') else coord[0])
                lon = float(coord[1].item() if hasattr(coord[1], 'item') else coord[1])
                AIRPORTS[code.upper()] = (name, lat, lon)
        except (IndexError, TypeError):
            continue
    
    # Load hub codes and coordinates
    HUB_COORDS = data['Hub_coords']
    for i in range(len(data['code_hub'])):
        try:
            code_arr = data['code_hub'][i][0]
            code = str(code_arr[0]) if code_arr.size > 0 else None
            if code:
                code = code.upper()
                HUB_CODES.append(code)
                HUB_INDEX[code] = i
                coord = HUB_COORDS[i]
                if code in AIRPORTS:
                    name = AIRPORTS[code][0]
                else:
                    name = code
                lat = float(coord[0].item() if hasattr(coord[0], 'item') else coord[0])
                lon = float(coord[1].item() if hasattr(coord[1], 'item') else coord[1])
                AIRPORTS[code] = (name, lat, lon)
        except (IndexError, TypeError):
            continue
    
    # Load adjacency matrix
    A_HUB = data['A_hub']
    if hasattr(A_HUB, 'toarray'):
        A_HUB = A_HUB.toarray()
    
    # Build emission-weighted distance matrix for connected routes
    n = len(HUB_CODES)
    EMISSION_MATRIX = np.zeros((n, n))
    
    for i in range(n):
        for j in range(n):
            if A_HUB[i, j] > 0:  # Route exists
                lat1, lon1 = HUB_COORDS[i]
                lat2, lon2 = HUB_COORDS[j]
                dist = haversine_distance(lat1, lon1, lat2, lon2)
                EMISSION_MATRIX[i, j] = calculate_emissions(dist)
    
    route_count = np.count_nonzero(A_HUB) // 2  # Undirected, so divide by 2
    print(f"Loaded {len(AIRPORTS)} airports ({len(HUB_CODES)} hubs, {route_count} routes)")


@dataclass
class AttendeeGroup:
    code: str
    name: str
    attendees: int
    lat: float
    lon: float
    hub_index: int | None  # Index in hub network, or None if not a hub


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in km using Haversine formula."""
    R = 6371
    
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
        return distance_km * 0.20
    elif distance_km <= 8000:
        return distance_km * 0.25
    else:
        return distance_km * 0.30


def find_nearest_hub(lat: float, lon: float) -> tuple[int, float]:
    """Find the nearest hub airport to given coordinates."""
    min_dist = float('inf')
    nearest_idx = 0
    
    for i, (hub_lat, hub_lon) in enumerate(HUB_COORDS):
        dist = haversine_distance(lat, lon, hub_lat, hub_lon)
        if dist < min_dist:
            min_dist = dist
            nearest_idx = i
    
    return nearest_idx, min_dist


def find_airport(code_or_name: str) -> tuple[str, str, float, float] | None:
    """Look up airport by code or partial name match."""
    code_or_name = code_or_name.strip().upper()
    
    if code_or_name in AIRPORTS:
        name, lat, lon = AIRPORTS[code_or_name]
        return (code_or_name, name, lat, lon)
    
    code_or_name_lower = code_or_name.lower()
    for code, (name, lat, lon) in AIRPORTS.items():
        if name and code_or_name_lower in name.lower():
            return (code, name, lat, lon)
    
    return None


def load_venue_candidates(file_path: str) -> list[str]:
    """Load candidate venue airport codes from a file.
    
    Supports:
    - One airport code per line (e.g., LHR\\nJFK\\nCDG)
    - CSV with 'airport' or 'code' column
    """
    candidates = []
    
    with open(file_path, 'r', encoding='utf-8') as f:
        first_line = f.readline().strip()
        f.seek(0)
        
        # Check if it's a CSV with headers
        if ',' in first_line and any(h in first_line.lower() for h in ['airport', 'code', 'venue', 'city']):
            reader = csv.DictReader(f)
            fieldnames_lower = {fn.lower().strip(): fn for fn in reader.fieldnames}
            
            col = None
            for key in ['airport', 'code', 'venue', 'city', 'iata']:
                if key in fieldnames_lower:
                    col = fieldnames_lower[key]
                    break
            
            if col:
                for row in reader:
                    code = row[col].strip().upper()
                    if code:
                        candidates.append(code)
        else:
            # Simple format: one code per line
            for line in f:
                code = line.strip().upper()
                if code and not code.startswith('#'):
                    # Handle comma-separated on same line too
                    for c in code.split(','):
                        c = c.strip()
                        if c:
                            candidates.append(c)
    
    return candidates


def load_attendees(csv_path: str, map_to_hub: bool = False) -> list[AttendeeGroup]:
    """Load attendee data from CSV file.
    
    Args:
        csv_path: Path to CSV file
        map_to_hub: If True, map non-hub airports to nearest hub. 
                    If False, non-hub airports will be rejected.
    """
    attendees = []
    
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        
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
            sys.exit(1)
        
        for row in reader:
            airport_input = row[airport_col].strip()
            count = int(row[attendees_col])
            
            result = find_airport(airport_input)
            if result is None:
                print(f"Warning: Unknown airport '{airport_input}' - skipping")
                continue
            
            code, name, lat, lon = result
            
            # Check if airport is a hub
            if code.upper() in HUB_INDEX:
                hub_idx = HUB_INDEX[code.upper()]
            elif map_to_hub:
                hub_idx, dist = find_nearest_hub(lat, lon)
                nearest_hub = HUB_CODES[hub_idx]
                print(f"  Note: {code} is not a hub, mapping to {nearest_hub} ({dist:.0f} km away)")
            else:
                print(f"Error: '{code}' is not a hub airport. Use --map-to-hub to map to nearest hub.")
                print(f"  Hint: Search for nearby hubs with: --search {airport_input}")
                sys.exit(1)
            
            attendees.append(AttendeeGroup(
                code=code,
                name=name,
                attendees=count,
                lat=lat,
                lon=lon,
                hub_index=hub_idx
            ))
    
    return attendees


def compute_shortest_paths():
    """Compute all-pairs shortest paths using Dijkstra on the flight network."""
    dist_matrix = csgraph.dijkstra(
        EMISSION_MATRIX, 
        directed=False,
        return_predecessors=False
    )
    return dist_matrix


def calculate_venue_emissions_dijkstra(
    venue_hub_idx: int,
    attendees: list[AttendeeGroup],
    shortest_paths: np.ndarray
) -> float:
    """Calculate total emissions using shortest paths on flight network."""
    total = 0.0
    
    for group in attendees:
        origin_idx = group.hub_index
        
        if origin_idx == venue_hub_idx:
            emissions = 0.0
        else:
            emissions = shortest_paths[origin_idx, venue_hub_idx]
            if np.isinf(emissions):
                # No path exists - fall back to direct distance
                venue_lat, venue_lon = HUB_COORDS[venue_hub_idx]
                dist = haversine_distance(group.lat, group.lon, venue_lat, venue_lon)
                emissions = calculate_emissions(dist)
        
        # Round trip
        total += emissions * 2 * group.attendees
    
    return total


def find_optimal_venue(
    attendees: list[AttendeeGroup], 
    candidate_codes: list[str] | None = None,
    use_dijkstra: bool = True
) -> tuple[str, str, float, list[tuple[str, str, float]]]:
    """Find the optimal conference venue using Dijkstra on flight network."""
    
    if candidate_codes is None:
        candidate_codes = HUB_CODES
    
    # Compute shortest paths
    if use_dijkstra:
        shortest_paths = compute_shortest_paths()
    
    results = []
    
    for code in candidate_codes:
        code = code.upper()
        if code not in HUB_INDEX:
            continue
        
        venue_idx = HUB_INDEX[code]
        name = AIRPORTS.get(code, (code, 0, 0))[0]
        
        if use_dijkstra:
            emissions = calculate_venue_emissions_dijkstra(venue_idx, attendees, shortest_paths)
        else:
            lat, lon = HUB_COORDS[venue_idx]
            emissions = sum(
                calculate_emissions(haversine_distance(g.lat, g.lon, lat, lon)) * 2 * g.attendees
                for g in attendees
            )
        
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
        '-v', '--venues-file',
        type=str,
        help='File with candidate venue codes (one per line, or CSV with "airport" column)'
    )
    
    parser.add_argument(
        '-n', '--top',
        type=int,
        default=10,
        help='Show top N venues (default: 10)'
    )
    
    parser.add_argument(
        '--direct',
        action='store_true',
        help='Use direct distances instead of flight network routing'
    )
    
    parser.add_argument(
        '--map-to-hub',
        action='store_true',
        help='Map non-hub origin airports to nearest hub (default: reject non-hubs)'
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
    attendees = load_attendees(args.csv_file, map_to_hub=args.map_to_hub)
    
    if not attendees:
        print("Error: No valid attendee data found")
        sys.exit(1)
    
    # Display input summary
    print("\nAttendee origins:")
    total_attendees = 0
    for group in attendees:
        short_name = group.name[:35] + "..." if group.name and len(group.name) > 35 else group.name
        hub_code = HUB_CODES[group.hub_index]
        hub_note = "" if group.code.upper() == hub_code else f" (via {hub_code})"
        print(f"  {group.code:5} {short_name or 'N/A':40} {group.attendees:4} people{hub_note}")
        total_attendees += group.attendees
    print(f"  {'':5} {'TOTAL':40} {total_attendees:4} people\n")
    
    # Load candidate venues
    candidates = []
    if args.candidates:
        candidates.extend([c.upper() for c in args.candidates])
    if args.venues_file:
        file_candidates = load_venue_candidates(args.venues_file)
        candidates.extend(file_candidates)
        print(f"Loaded {len(file_candidates)} candidate venues from: {args.venues_file}")
    
    # Validate candidates are hubs
    if candidates:
        valid_candidates = []
        for code in candidates:
            if code in HUB_INDEX:
                valid_candidates.append(code)
            else:
                print(f"Warning: '{code}' is not a hub airport - skipping as venue candidate")
        candidates = valid_candidates
        
        if not candidates:
            print("Error: No valid venue candidates remaining")
            sys.exit(1)
        
        print(f"Venue candidates: {', '.join(candidates)}\n")
    else:
        candidates = None  # Use all hubs
    
    # Find optimal venue
    use_dijkstra = not args.direct
    routing_method = "flight network (Dijkstra)" if use_dijkstra else "direct distances"
    print(f"Routing: {routing_method}\n")
    
    best_code, best_name, best_emissions, all_results = find_optimal_venue(
        attendees, candidates, use_dijkstra
    )
    
    if not best_code:
        print("Error: No valid venue candidates found")
        sys.exit(1)
    
    # Display results
    print(f"Top {min(args.top, len(all_results))} venue options:\n")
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
