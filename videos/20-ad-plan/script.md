# 20 Who's Keeping the Plan? (first paid ad)

**Takeaway:** Your AI agents build fast but don't share a plan. Dandy is the planning tool built for AI agents:
one live map every agent reads before it builds and updates when it's done, so you see the whole project without
reading code.

**Kind:** ad (new fifth kind, Nov 28): a straight product pitch for paid placements, aimed at business owners and
team leads. No metaphor, no Dandy Man, Dandy named at the turn. End card without him, with "Book a demo" in place
of the free trial line (style/contract.json copy_rules.end_card_lines_ad).

**Canvases:** square 1080x1080 for the LinkedIn feed and vertical 1080x1920, rendered together from one spec.
Built to work with the sound off: every beat has its key phrase on screen, and captions are burned in.

**Look (new): Ad Stage.** The house purple void, a visual stage in the middle and one key phrase above it. Agent
windows (dark, typing), a stale tracker board, then the Dandy map (five pieces of a project with their
dependencies) that the agents plug into. Renderer: videos/20-ad-plan/ad/render_ad.py.

**Length:** about 30 s at a steady read (draft cut 29.5 s). Charlie records the narration; the cut follows his
read (voiceover/ad.json).

## Narration

Your team's AI agents build fast. But who's keeping the plan?

Every agent starts from scratch, none of them know what the others changed, and your plan is out of date by lunch.

Dandy is the planning tool built for AI agents. Your project lives as one live map. Every agent reads it before it
builds and updates it when it's done.

So you see what's built, what's in progress, and what depends on what, without reading a line of code.

Book a demo at dandylabs.dev.

## Scenes (draft seconds)

| Sec | Visual | On-screen phrase |
| --- | --- | --- |
| 0-3.4 | Three agent windows typing fast. First frame is the thumbnail. | Your agents build fast. Who's keeping the plan? |
| 3.4-7.5 | The windows drift apart; each flashes and wipes clean (a fresh session). | Every session starts from scratch. |
| 7.5-10.6 | A tracker board fades in between them, "Updated 3 days ago"; its cards go grey and red. | The plan is stale by lunch. |
| 10.6-13.2 | The windows dock on the left; the board turns into the Dandy map and its pieces pop in with their links. | The planning tool built for AI agents. |
| 13.2-19.4 | Cables plug each agent into the map. Light runs map to agent (reads it), then agent to map (updates it), and the finished pieces tick to done. | One live plan your agents keep current. |
| 19.4-26.2 | The agents step away; the map centres. Done, in progress and up next show on every piece; light runs along each dependency. | See the whole project. No code required. |
| 26.2-29.5 | End card without Dandy Man: Dandy, dandylabs.dev, Book a demo. | |

## Accuracy notes

- "Reads it before it builds" and "updates it when it's done": agents read the graph over MCP before starting and
  write back status and schema changes.
- "Without reading a line of code": the map shows each piece's status and dependencies in the web app.
- The board's "Updated 3 days ago" and "out of date by lunch" are illustrative. No speed, cost or token numbers,
  no customer names, no competitor named or shown.

## Messaging check

- Leads with the problem, one idea, short plain sentences, no long dashes, no banned phrases.
- "The planning tool built for AI agents" follows the Nov 28 positioning; the Messaging Rules node in Dandy still
  says otherwise and needs updating.
- CTA is a demo, not the trial; the site needs a clear "Book a demo" path before the ad runs.
