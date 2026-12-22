"""The connection engine of the new version (trane-a91).

Code computes the connections between records and between tracks on five layers: social, historical, critical,
sound and tune. No model proposes a connection. `docs/architecture.md`, "The connections", describes it.

    uv run python -m trane.v2.connect run [--no-classes] [--packs DIR]   # compute everything, write the store
    uv run python -m trane.v2.connect classify [--budget USD]            # the one model call: class the linking texts
    uv run python -m trane.v2.connect show <record> [--tracks]           # print the connections of one record
    uv run python -m trane.v2.connect nominate [--show]                  # the pairs that one chapter treats together

One module per layer (`social`, `historical`, `critical`, `sound`, `tune`), `aggregate` for the sum and the store,
`clips` for the audible windows, `settings` for every weight, `review` for the proof.
"""
