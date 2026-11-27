"""Print the path of the igtmarkdown pandoc filter: ``pandoc --lua-filter "$(python -m igtcorpus.pandoc)"``."""

from igtcorpus.pandoc import FILTER

print(FILTER)
