# sentibell-videos

Makes the narrated Bitcoin and Ethereum chart videos shown on [sentibell.com](https://sentibell.com/#videos).

Three videos every weekday, on GitHub's own machines:

| Video | When |
| --- | --- |
| After the US market close | 16:50 New York time |
| Before the European market opens | 07:12 London time |
| One hour after the US market opens | 10:22 New York time |

Each run reads the public site, records its Analysis tab, adds an English voice
([Kokoro](https://github.com/thewh1teagle/kokoro-onnx), voice `af_heart`) and uploads the result to the site.
There are no secrets here: the site accepts an upload only with this repository's own GitHub identity token.

To make one by hand: Actions, **video**, **Run workflow**, then pick the video.

Sentibell is a study of market sentiment. It is not investment advice.
