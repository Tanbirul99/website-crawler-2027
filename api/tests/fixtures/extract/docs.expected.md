# Quickstart

This guide shows how to install the Tidewater SDK and request a tide forecast for any coastal station. You need Python 3.11 or newer and a free API key.

## Install

Install the package from PyPI:

`pip install tidewater`

## Make your first request

Create a client with your key and ask for the next three high tides:

```python
from tidewater import Client

client = Client(api_key="YOUR_KEY")
forecast = client.forecast(station="chittagong", days=1)
for tide in forecast.high_tides[:3]:
    print(tide.time, tide.height_m)
```

### Parameters

| Name | Type | Description |
|---|---|---|
| `station` | string | Station id from the station list |
| `days` | integer | Forecast length, 1 to 7 days |

## Next steps

Read the [authentication guide](https://site.example/guides/auth/) to keep your key safe, or browse the [API reference](https://site.example/reference/) for every endpoint.
