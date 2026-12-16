"""Source fetchers. Each module exposes ``fetch(ctx) -> dict`` (a run summary).

``ctx`` is a :class:`alchemy.nigredo.FetchContext` with ``cfg``, ``client`` (PoliteClient),
``landing`` (Landing for this source/run), ``settings`` (the ``[sources.<key>]`` table)
and ``log``.
"""

SOURCES = ("police", "fsa", "companies_house", "ons_prc", "moj")
