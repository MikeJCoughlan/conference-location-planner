# Conference Venue Optimizer

A CLI tool that finds the optimal city to hold a conference by minimizing total CO2 emissions from attendee flights.

## Overview

Given a list of origin cities/airports and the number of attendees traveling from each, this tool calculates which venue location would result in the lowest total carbon emissions from all flights.

The tool uses:
- **Dijkstra's algorithm** on the real flight network to find optimal routes
- **8,217 actual flight routes** connecting 374 hub airports
- **5,654 airports** worldwide from the OpenFlights dataset
- **Haversine formula** for accurate great-circle distance calculations
- **Distance-based emission rates** per the methodology below

## Emission Rates

| Flight Type | Distance | Rate (kg CO2e / person / km) |
|-------------|----------|------------------------------|
| Short haul | < 1,500 km | 0.20 |
| Long haul | 1,500 - 8,000 km | 0.25 |
| Super long haul | > 8,000 km | 0.30 |

*Emissions are calculated for round-trip travel.*

**Note:** The algorithm finds routes through the actual flight network using Dijkstra's shortest path. Multi-leg routes through hubs can result in lower emissions than direct long-haul flights because each segment uses the appropriate rate band.

## Installation

Requires Python 3.10+ and scipy:

```bash
pip install scipy
```

## Usage

### Basic Usage

```bash
python3 conference_optimizer.py attendees.csv
```

### Input CSV Format

The CSV file should have two columns: airport/city and number of attendees.

**Using IATA airport codes (recommended):**
```csv
airport,attendees
LHR,15
JFK,10
NRT,5
SYD,3
```

**Using airport names:**
```csv
city,attendees
Heathrow,15
Kennedy,10
Narita,5
Sydney,3
```

Supported column names:
- Airport column: `airport`, `code`, `origin`, `city`, `name`, `location`, `iata`
- Attendee column: `attendees`, `count`, `number`, `people`, `n`, `passengers`

### Command Line Options

```
usage: conference_optimizer.py [-h] [-c CANDIDATES [CANDIDATES ...]] 
                               [-v VENUES_FILE] [-n TOP] [--direct] 
                               [--map-to-hub] [--list-hubs] [--search SEARCH]
                               [csv_file]

Options:
  csv_file              CSV file with origin airports and attendee counts
  -c, --candidates      Limit venue candidates to specific airport codes
  -v, --venues-file     File with candidate venue codes (one per line or CSV)
  -n, --top             Number of top venues to display (default: 10)
  --direct              Use direct great-circle distances instead of flight network
  --map-to-hub          Map non-hub origin airports to nearest hub
  --list-hubs           List all 374 hub airports and exit
  --search SEARCH       Search for an airport by code or name
  -h, --help            Show help message
```

**Notes:**
- Origin airports must be hub airports by default. Use `--map-to-hub` to allow non-hub airports.
- Venue candidates can be specified via `-c` (command line) and/or `-v` (file). Both are merged if used together.

### Examples

**Find optimal venue from a CSV file:**
```bash
python3 conference_optimizer.py example_attendees.csv
```

**Show top 20 venue options:**
```bash
python3 conference_optimizer.py attendees.csv -n 20
```

**Limit candidates to specific airports:**
```bash
python3 conference_optimizer.py attendees.csv -c LHR CDG FRA AMS BRU
```

**Search for an airport:**
```bash
python3 conference_optimizer.py --search tokyo
python3 conference_optimizer.py --search JFK
```

**List all hub airports:**
```bash
python3 conference_optimizer.py --list-hubs
```

**Use direct distances (ignore flight network):**
```bash
python3 conference_optimizer.py attendees.csv --direct
```

**Limit to specific venue options (command line):**
```bash
python3 conference_optimizer.py attendees.csv -c LHR CDG FRA AMS
```

**Limit to venue options from file:**
```bash
python3 conference_optimizer.py attendees.csv -v venue_options.txt
```

## Example Output

```
Loaded 5654 airports (374 hubs, 8217 routes)

Loading attendees from: example_attendees.csv

Attendee origins:
  LHR   London Heathrow Airport                    15 people
  CDG   Charles de Gaulle International Air...     12 people
  FRA   Frankfurt am Main International Air...      8 people
  JFK   John F Kennedy International Airpor...     10 people
  NRT   Narita International Airport                5 people
  SYD   Sydney Kingsford Smith Internationa...      3 people
        TOTAL                                      53 people

Routing: flight network (Dijkstra)

Top 10 venue options:

  Rank  Code   Airport                                  kg CO2e  Per Person
  ----- ------ ---------------------------------------- -------- ----------
  1     LHR    London Heathrow Airport                    75,393      1,423 ← BEST
  2     CDG    Charles de Gaulle International Airpo...   76,207      1,438
  3     BRU    Brussels Airport                           76,392      1,441
  4     AMS    Amsterdam Airport Schiphol                 77,128      1,455
  5     LUX    Luxembourg-Findel International Airpo...   77,596      1,464
  ...

✓ Recommended venue: LHR - London Heathrow Airport
  Total emissions: 75,393 kg CO2e (75.4 tonnes)
```

## Algorithm

The tool uses **Dijkstra's algorithm** to find the minimum-emission path through the actual flight network:

1. Loads the flight network graph (374 hub airports, 8,217 routes)
2. Weights each edge by its emission cost (distance × rate)
3. For each candidate venue, computes shortest paths from all origin hubs
4. Sums emissions × attendees for all origins
5. Returns venues ranked by total emissions

If an origin airport is not a hub, it's mapped to the nearest hub for routing purposes.

## Data Source

Airport data is loaded from `reduced_flights.mat`, which contains coordinates and connectivity information for airports worldwide, derived from the OpenFlights database.

## Files

- `conference_optimizer.py` - The CLI tool
- `example_attendees.csv` - Sample input file (multiple cities worldwide)
- `test_europe_us.csv` - Test file (Europe + US attendees only)
- `test_same_city.csv` - Test file (all attendees from one city)
- `test_one_distant.csv` - Test file (many from one city, one distant)
- `venue_options.txt` - Sample venue candidates file
- `reduced_flights.mat` - Airport database (required)

### Venue Options File Format

```
# Lines starting with # are comments
LHR
CDG
FRA
AMS
```

Or CSV format with header:
```csv
airport,city
LHR,London
CDG,Paris
FRA,Frankfurt
```
