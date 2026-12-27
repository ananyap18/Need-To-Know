"""The GitHub connector: index an organisation's READMEs and issues with GitHub's own access
rules (D-059). `snapshot` holds what GitHub says; `mapping` turns it into groups and access
lists; the writer applies that to the database and the sync keeps it current.
"""
