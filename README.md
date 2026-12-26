# fullgrownmix.com

Full grown sizes, weight charts by age and calculators for mixed breed dogs. Static site on GitHub Pages.

```
python3 generate.py     # data/ + static/ -> docs/
```

- `data/mixes.yaml`: one entry per breed pair, with sources. Alternative names redirect (see `build_redirects`).
- `data/breeds.yaml`: parent breed weights (Association for Pet Obesity Prevention).
- `data/growth.csv`: weight at each age as per mille of the 24-month median, by adult size class (1 = under 6.5 kg ... 6 = 40 kg and over) and sex. Our calculation from the Salt et al. 2017 dataset, CC BY 4.0, doi 10.17638/datacat.liverpool.ac.uk/377.
- `data/dogs.json`: approved dogs from owners.

The build stops on missing or duplicate descriptions (120 to 160 characters), titles over 60 characters, broken internal links and em dashes. Never edit `docs/` by hand.

Owner data stages per mix: from 10 dogs their weights appear as dots on the chart, from 30 full grown dogs the page shows their own median and range.
