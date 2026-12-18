"""Mock HR system: a stand-in for Workday that holds Acme's pay and enforces its own rules.

A separate service. NeedToKnow never reads its data: it can only call the API with the user's
own token, and gets back what this service's rules allow that user to see.
"""
