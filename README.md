# Satellite Imagery CLI (Planet, Maxar, Sentinel-2)

Simple CLI to query the latest available imagery for a location. It supports:

- **Sentinel-2 (public, no signup required)** for a guaranteed working end-to-end download.
- **Planet SkySat** (requires Planet account + API key).
- **Maxar** (requires Maxar account + API key).
- **SkySat demo + Maxar demo** (bundled sample imagery for offline verification).

## Requirements

- Python 3.9+
- Planet or Maxar API key (optional for those providers)

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create an env file with your Planet or Maxar API key (optional for Sentinel):

```bash
cp .env.example .env
```

Edit `.env` and set `PLANET_API_KEY` and/or `MAXAR_API_KEY` if you plan to use those providers.

## Usage

Default coordinates are set to `21.939250, 33.637944` (from the provided Google Maps link).

```bash
python src/skysat_latest.py
```

By default, this runs the **Sentinel-2** provider (no API key required).

**Guaranteed working example (no signup required):**

```bash
python src/skysat_latest.py --provider sentinel --download sentinel_latest.tif --min-date 2025-01-25
```

This uses the public Sentinel-2 STAC API and downloads the latest visual asset to a local file.

**Guaranteed working SkySat demo (no signup required):**

```bash
python src/skysat_latest.py --provider skysat-demo --download skysat_demo.jpg
```

**Guaranteed working Maxar demo (no signup required):**

```bash
python src/skysat_latest.py --provider maxar-demo --download maxar_demo.jpg
```

The demo providers use bundled sample imagery so you can verify the end-to-end flow without credentials.

Optional arguments:

```bash
python src/skysat_latest.py --lat 21.939250 --lon 33.637944 --item-type SkySatScene --limit 5
```

To query Maxar imagery (sub-30 cm/pixel filter applied):

```bash
python src/skysat_latest.py --provider maxar --lat 21.939250 --lon 33.637944
```

The script prints a JSON payload with the latest result fields (field names vary slightly by provider):

- `id`
- `acquired` / `datetime`
- `cloud_cover`
- `item_type`
- `thumbnail`

## Notes

- The search uses a small cloud cover filter (`<= 0.3`) for higher quality scenes. Adjust with `--cloud-cover` if needed.
- Results are filtered to imagery on or after `2025-01-25` by default. Override with `--min-date YYYY-MM-DD`.
- `SkySatScene` is typically the most useful item type, but `SkySatCollect` can be requested with `--item-type`.
- Maxar requests use a STAC-style query and default collection `maxar-worldview`. Use `--maxar-collection` if your account uses a different collection.

## Step-by-step signup (optional providers)

### Planet (SkySat)

1. Create a Planet account: https://www.planet.com/ (choose a plan that includes the Data API).
2. Navigate to your user settings and create an API key.
3. Copy the key into `.env` as `PLANET_API_KEY=...`.
4. Run:

   ```bash
   python src/skysat_latest.py --provider planet --download planet_latest.jpg
   ```

   (The download will use the thumbnail link, which is typically accessible with your API key.)

### Maxar

1. Go to https://www.maxar.com and open the **Contact** page (or “Talk to Sales”).
2. Submit a request for **Maxar imagery / SecureWatch** access. In the form, mention you want **API access** (STAC/Discovery) for satellite imagery.
3. A Maxar representative will contact you to discuss licensing and pricing. This is a commercial service; most users need a paid agreement.
4. After approval, Maxar will provision your account and provide API credentials. Ask which STAC collection name you should use.
5. Set the key in `.env` as `MAXAR_API_KEY=...`.
6. Run:

   ```bash
   python src/skysat_latest.py --provider maxar --download maxar_latest.jpg
   ```

   Use `--maxar-collection` if your account uses a different collection name.
