# Unused drug authorisations

Checks the public medicine registers of France, Spain, Portugal, Italy, Czechia, Croatia and Latvia every day for valid
marketing authorisations whose medicine is not on the market.
The newest results are in the branch `results`, in the file `latest.json.gz`. The website loads them from there.

`scan.py` runs the scan, `translate.py` finds the English names, `seed.json.gz` holds the first results.
