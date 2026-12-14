"""Streams through a CSV file row by row instead of loading it all into
memory at once (unlike json.load()), looping back to the start once it
hits the end - the same small utility the rest of this repo already uses
(common/utils/csvreader.py, also packaged as locust_plugins.csvreader).
Vendored here rather than imported from common/, matching this project's
existing choice to stay self-contained.
"""

import csv


class CSVReader:
    """Read rows from a CSV file as plain lists, looping back to the start
    once exhausted."""

    def __init__(self, file, **kwargs):
        try:
            file = open(file)
        except TypeError:
            pass  # "file" was already a pre-opened file-like object
        self.file = file
        self.reader = csv.reader(file, **kwargs)

    def __next__(self):
        try:
            return next(self.reader)
        except StopIteration:
            self.file.seek(0, 0)
            return next(self.reader)

    def __iter__(self):
        return self


class CSVDictReader:
    """Same as CSVReader, but each row comes back as a dict keyed by the
    CSV's own header row."""

    def __init__(self, file, **kwargs):
        try:
            file = open(file)
        except TypeError:
            pass
        self.file = file
        self.reader = csv.DictReader(file, **kwargs)

    def __next__(self):
        try:
            return next(self.reader)
        except StopIteration:
            self.file.seek(0, 0)
            next(self.reader)  # skip the header line
            return next(self.reader)

    def __iter__(self):
        return self
