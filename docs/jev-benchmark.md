# JEV triage and application benchmark

JEV is an optional structured classifier for the dashboard's triage graph. It
does not write assistant replies or call tools. When JEV is unavailable or its
answer cannot be used, Tini falls back to the existing small-model classifier.

## Configure JEV

Set `TYPESAFE_API_KEY` in the local `.env` file, then open dashboard
`#settings` and turn on JEV triage. Saving applies the setting to new turns
without restarting the dashboard. The current classifier also needs a working
small model from the configured provider. Turn JEV off to use the existing
classifier and the current graph-workflow setting.

## Compare application speed

Open `#compare/jev` and run the application benchmark. It sends a fixed set of
synthetic messages through the same quick-reply path twice: once with the
current classifier and once with JEV. No chat history, personal messages, or
tools are used by this benchmark.

The report shows classifier latency and total quick-turn latency separately,
including p50 and p95, route accuracy, valid paired sample counts, errors, and
the percentage latency difference. A lower latency is faster. Results depend
on network conditions and the configured models. They describe this synthetic
quick-reply suite only, not turns that need memory, tools, or the full agent
loop. Failed or invalid samples are not counted as successful measurements.

The existing JEV-vs-baseline comparison is a separate state-only model
evaluation. Its latency is not end-to-end application latency.
