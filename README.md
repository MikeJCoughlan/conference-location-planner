# Conference Venue Optimizer

A CLI tool that finds the optimal city to hold a conference by minimizing total CO2 emissions from attendee flights.

## Overview

Given a list of origin cities/airports and the number of attendees traveling from each, this tool calculates which venue location would result in the lowest total carbon emissions from all flights.

The tool uses:
- **5,654 airports** worldwide from the OpenFlights dataset
- **374 major hub airports** as default venue candidates
- **Haversine formula** for accurate great-circle distance calculations
- **Distance-based emission rates** per the methodology below

## Emission Rates

| Flight Type | Distance | Rate (kg CO2e / person / km) |
|-------------|----------|------------------------------|
| Short haul | < 1,500 km | 0.20 |
| Long haul | 1,500 - 8,000 km | 0.25 |
| Super long haul | > 8,000 km | 0.30 |

*Emissions are calculated for round-trip travel.*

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
usage: conference_optimizer.py [-h] [-c CANDIDATES [CANDIDATES ...]] [-n TOP]
                               [--all-airports] [--list-hubs] [--search SEARCH]
                               [csv_file]

Options:
  csv_file              CSV file with origin airports and attendee counts
  -c, --candidates      Limit venue candidates to specific airport codes
  -n, --top             Number of top venues to display (default: 10)
  --all-airports        Consider all 5,654 airports, not just hubs
  --list-hubs           List all 374 hub airports and exit
  --search SEARCH       Search for an airport by code or name
  -h, --help            Show help message
```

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

**Consider all airports (not just hubs):**
```bash
python3 conference_optimizer.py attendees.csv --all-airports
```

## Example Output

```
Loaded 5654 airports (374 hubs)

Loading attendees from: example_attendees.csv

Attendee origins:
  LHR   London Heathrow Airport                    15 people
  CDG   Charles de Gaulle International Air...     12 people
  FRA   Frankfurt am Main International Air...      8 people
  JFK   John F Kennedy International Airpor...     10 people
  NRT   Narita International Airport                5 people
  SYD   Sydney Kingsford Smith Internationa...      3 people
        TOTAL                                      53 people

Top 10 venue options from hub airports:

  Rank  Code   Airport                                  kg CO2e  Per Person
  ----- ------ ---------------------------------------- -------- ----------
  1     LHR    London Heathrow Airport                    90,872      1,715 ← BEST
  2     LCY    London City Airport                        90,930      1,716
  3     LGW    London Gatwick Airport                     91,057      1,718
  4     STN    London Stansted Airport                    91,060      1,718
  5     LTN    London Luton Airport                       91,096      1,719
  ...

✓ Recommended venue: LHR - London Heathrow Airport
  Total emissions: 90,872 kg CO2e (90.9 tonnes)
```

## Data Source

Airport data is loaded from `reduced_flights.mat`, which contains coordinates and connectivity information for airports worldwide, derived from the OpenFlights database.

## Files

- `conference_optimizer.py` - The CLI tool
- `example_attendees.csv` - Sample input file
- `reduced_flights.mat` - Airport database (required)
