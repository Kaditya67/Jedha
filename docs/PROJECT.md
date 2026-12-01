# Jedha

> *A desert moon of pilgrims, kyber light, and the quiet weight of judgment.*

**Jedha** is named for the holy moon of the Star Wars galaxy — the ancient
world where pilgrims came to weigh their intentions against the light, where
kyber crystals were guarded, and where the archives of the Temple kept the
memory of every traveler. In the same spirit, this service is a small
sanctuary at the edge of a larger system: a gate where requests arrive as
pilgrims, are measured against truth, and leave with an honest verdict.

## The Idea

Just as the Temple of Jedha rose from the sand to protect what was sacred,
this project rises from a fastapi_template to protect the one thing a health
and nutrition platform cannot afford to lose — **trust**.

Each request carries a person's constraints: allergens, dietary vows, medical
limits. Each product carries its own ingredients and claims. Jedha stands
between them, a lamp in the dust, and asks a single question:

> *Is this good for me?*

## The Architecture as Allegory

- **The Pilgrims** — `app/lothal/` receives user profiles and product details,
  the travelers seeking guidance.
- **The Determined Gate** — `app/lothal/algorithm.py` is the first keeper at
  the door: clear truths are answered without waking the oracle, sparing time
  and cost.
- **The Oracle** — `app/ai/` is the kyber-lit intelligence, a central service
  that consults Gemini with structured schema, rotating keys like candles
  between watchmen so the light never goes out.
- **The Archive** — `app/ai/models.py` records every consultation in
  `ai_transaction_audits`: what was asked, what was answered, which keeper of
  the keys spoke, and how long the judgment took.
- **The Watchtower** — `app/users/` admits only those who bear a valid token,
  and the **Sentinels** in `app/core/middleware.py` keep the walls: security
  headers, rate limits, caches.

## A Note on the Name

Jedha was not a place of power. It was a place of meaning. That is the standard
this codebase aims for — not merely to answer requests quickly, but to answer
them carefully, traceably, and with the humility that health deserves.

---

*“The strongest stars have hearts of kyber.”*
