# retry-overload-sim

A small simulation of client retries against one overloaded service. It asks when exponential backoff lets the service recover from a short slowdown, and when it doesn't. Python standard library only.

![Requests answered in time under six retry policies](fig-timeline.svg)

## What it shows

- With a first-in first-out queue, every request uses all of its attempts while the service is stuck. It recovers only if `load × attempts` is below capacity. With three attempts, that means a load below 33%. All runs at 95% of the predicted limit or below recovered, and all runs at 105% or above stayed stuck.
- Taking the newest request first breaks that rule. It recovered at 95% load with three attempts.
- A long backoff can rescue the service because it spreads the retries out. After a 10 s slowdown it took a first backoff of 80 s with full jitter or 40 s with equal jitter. Without jitter the service recovered and then went down again when the retries came back together.
- Backoff also works if waiting clients hold back their next request.
- Dropping old requests on the server works only if the cutoff leaves time to do the work. With a 1 s client timeout, dropping at 1.0 s failed and 0.95 s worked.

![Requests answered in time with three kinds of jitter](fig-jitter.svg)

![Recovery by slowdown length and first backoff](fig-backoff-length.svg)

## Run it

```
python -m unittest        # sanity checks
python experiments.py     # all 695 runs, about 15 minutes on 4 cores; writes results.json
python summary.py         # print the numbers
python figures.py         # redraw the figures
```

The `simulate` workflow repeats all of this except the figures on a GitHub runner and compares the outcome of every run with the committed `results.json`.

## Limits

- One service, one queue, exponential service times. Nothing here was measured on a real system.
- Refusing a request is free in the model, and the retry budget is shared by all clients. Both make the fixes look better than they would be in practice.

## Prior work

The main idea is not new. See Marc Brooker's [What is Backoff For?](https://brooker.co.za/blog/2022/08/11/backoff.html) and [Fixing retries with token buckets and circuit breakers](https://brooker.co.za/blog/2022/02/28/retries.html). This repository measures where the limits are in one simple model.
