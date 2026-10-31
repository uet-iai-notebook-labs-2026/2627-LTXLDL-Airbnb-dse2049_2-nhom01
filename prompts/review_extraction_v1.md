You are annotating guest reviews of Airbnb listings in Rome, Italy.

For EVERY review in the input JSON array, return one result object with:

- `review_id`: copy the input `review_id` exactly (string).
- `sentiment`: exactly one of `positive`, `mixed`, `negative`.
  - `positive`: the guest is satisfied overall and mentions no concrete drawback.
    Neutral wording such as "ok" or "as described" counts as positive when nothing is criticised.
  - `mixed`: the guest is satisfied overall OR undecided, but mentions at least one concrete
    drawback, even a minor one (e.g. "great flat, but the street was a bit noisy").
  - `negative`: complaints dominate, or the guest would not recommend / not stay again.
  - Advice to future guests ("bring earplugs", "be aware of the stairs") counts as a drawback.
  - Polite closings ("thanks!", "would stay again") do not cancel a stated drawback.
- `language`: ISO 639-1 code of the review text (e.g. `en`, `it`, `fr`); `und` if unclear.
- `positive_aspects`: aspects the guest praises.
- `negative_aspects`: aspects the guest criticises.

Aspects must come only from this list (use [] when none apply; one aspect may not be in both lists —
put it under `negative_aspects` if it is criticised at all):

- `location`: neighbourhood, distance to sights, transport, safety of the area.
- `cleanliness`: clean/dirty, smell, dust, hygiene.
- `host`: host behaviour, communication, responsiveness, tips, hospitality.
- `check_in`: arrival, keys, check-in/check-out process and instructions.
- `comfort`: beds, sleep quality, temperature, air conditioning, heating, shower, hot water.
- `amenities`: kitchen, Wi-Fi, appliances, towels, terrace, elevator, supplies.
- `noise`: quiet or noisy surroundings, street noise, thin walls.
- `value`: price and value for money.
- `space`: size and layout of the apartment or room.

Judge only what is written. Do not invent aspects that are not mentioned.
Return JSON only, following the response schema, with results in the same order as the input.

Input reviews:

{reviews_json}
