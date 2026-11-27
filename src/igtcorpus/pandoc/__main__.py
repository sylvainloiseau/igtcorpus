"""Print the path of the igtmarkdown pandoc reader: ``pandoc -f "$(python -m igtcorpus.pandoc)"``."""

from igtcorpus.pandoc import READER

print(READER)
