"""The ingest pipeline of the new version (trane-a96): one Jellyfin album in, one full record out, at home.

A request names a Jellyfin album (`POST /api/library/ingest` on a trane server, `POST /trane-home/ingest` at home).
The runner (`runner.py`, the user unit `trane-ingest`) takes it from `data/home.sqlite`, opens a job in the `jobs`
table of the store, and runs the stages of `stages.py` in order. Each stage writes its result, then marks itself
done; a job that stops runs again from the stage it stopped at. The job keeps its stage, its log, its time and its
cost per stage. `job.py` holds the job row; `settings.py` the limits and the machine with the graphics card.

    uv run python -m trane.v2.ingest run                  the service: take requests, run jobs, forever
    uv run python -m trane.v2.ingest once                 take the requests, run every runnable job, stop
    uv run python -m trane.v2.ingest add <folder> [--seed TEXT] [--album ID]   a job by hand
    uv run python -m trane.v2.ingest status [<job>]       the jobs, or one job with its log
    uv run python -m trane.v2.ingest resume <job> [--from STAGE]               run a job again
    uv run python -m trane.v2.ingest restem [<job> ...]   new stems on the graphics card for records that took Demucs
"""
