# CoupBot

**[Play CoupBot in your browser](https://rishabmandyam.github.io/CoupBot/)** · [How it learns](docs/how-it-learns.md)

A bot that taught itself to play the bluffing card game [Coup](https://en.wikipedia.org/wiki/Coup_(card_game)), and a web table where you and your friends can try to beat it.

There are two games to choose from, each with its own table and its own bot: **classic** Coup, and the **expansion** with two sides and five new characters.

Each bot was given the rules and nothing else: no strategy, no example games. They learned when to lie, when to call a lie and when to keep quiet by playing millions of games, mostly against themselves.

![A game in progress: three bots across a green table, with the deck, the treasury and the discarded cards in the middle and a log of every turn on the right.](docs/table.png)

**Contents:** [Play](#play) · [Play with friends](#play-with-friends) · [The rules used here](#the-rules-used-here) · [The expansion](#the-expansion) · [How strong is it?](#how-strong-is-it) · [How it learns](#how-it-learns) · [Train your own](#train-your-own) · [Project layout](#project-layout) · [Tests](#tests) · [Limitations](#limitations)

## Play

[Open the game](https://rishabmandyam.github.io/CoupBot/), choose **Classic** or **Expansion**, pick one to five bots and press **Deal me in**. No account or installation is needed. The first deal downloads the rules and the selected bot. They run in your browser, so refreshing ends the game.

For a table with friends or your own card photos, [run the server locally](#run-the-server-locally). Only the host needs Python.

### Run the server locally

Use Python 3.10 or newer.

```bash
git clone https://github.com/RishabMandyam/CoupBot.git
cd CoupBot
python3 -m venv .venv
source .venv/bin/activate        # on Windows: .venv\Scripts\activate
pip install -e .
python -m coupbot.play
```

Your browser opens at `http://localhost:8000`. Pick **Classic** or **Expansion**, choose one to five bots and press **Deal me in**.

Both trained bots are included, so there is nothing to train first. Playing does not need PyTorch or a graphics card.

**Follow the action.** Moves are played out one at a time: claimed cards land in the middle, a challenge brings both players face to face before the card is turned over, and lost cards shatter on their way to the discards. **Speed** in the top bar makes this slower or faster, and the log on the right keeps the whole story, one block per turn. The speaker button turns on sound effects. If your system asks for reduced motion, the cards stay put.

**Want a coach?** When you are the only human at the table, turn on **Advice** in the top bar. Every button then shows how often the bot would make that move in your place, going only by what you can see. With more than one human the option disappears, because it would be cheating.

**See how it played out.** When a game ends, you can look behind the curtain:

- the cards everyone started with, and how often each player claimed, bluffed, got caught and challenged
- a chart of who was ahead after each turn
- every turn with the truth beside each claim, and what was put back in an exchange
- the moves where the bot, in your seat, would almost never have done what you did

![The review of a finished game: starting hands, a chart of each player's chance of winning, and the turns with every bluff marked.](docs/review.png)

**Use your own cards.** Put photos of your Coup cards in [`my-cards/`](my-cards/README.md) and the table shows them instead of the built-in characters, turned into pixel art to match the rest. Git ignores them, so they stay on your computer.

## Play with friends

The hosted game is for one person against bots. With the local server, up to six players share a table in any mix of people and bots.

**On the same Wi-Fi**

```bash
python -m coupbot.play --share
```

Press **Open a table**, then send your friends the link shown there, or read out the four-letter code. They need only a browser, and phones work well. If the link does not open for them, your computer's firewall is probably blocking incoming connections for Python.

**Over the internet**

Your computer needs a public address. A tunnel gives it a temporary one, for example with [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/):

```bash
python -m coupbot.play --no-browser
cloudflared tunnel --url http://localhost:8000     # in a second terminal
```

Open the address it prints yourself as well, and create the table there, so the link you share is the public one. There are no accounts: anyone who has the address can open a table while the tunnel is running.

**Good to know**

- Everyone who may challenge is asked at the same time, so big tables stay quick.
- If someone reloads the page or loses signal, their seat and cards are kept. After 30 seconds away, a bot plays for them until they return.
- Someone who arrives mid-game can watch, and is dealt in next round.
- The host can switch between the two games in the lobby, between rounds.
- The server sends each browser only what that player may see. Nobody can find your cards in the page source.

## The rules used here

These are the standard rules for two to six players. [The expansion](#the-expansion) adds to them.

| Role | Claim it to | Blocks |
|---|---|---|
| Duke | Take 3 coins | Foreign aid |
| Assassin | Pay 3 coins to make a rival lose a card | |
| Captain | Steal 2 coins from a rival | Stealing |
| Ambassador | Draw 2 cards and put 2 back | Stealing |
| Contessa | | Assassination |

Anyone can also take income (1 coin), take foreign aid (2 coins, any Duke can block) or launch a coup (7 coins, a rival loses a card, no defence). With 10 or more coins a coup is compulsory.

Groups play the details differently, so here is what happens at this table:

- **Several people want to challenge:** the first one clockwise from the player making the claim does it.
- **Caught bluffing an Assassin:** you lose a card but get your 3 coins back. If a Contessa blocks you instead, the coins are gone.
- **Wrongly challenging an Assassin aimed at you:** you lose a card, and may still claim the Contessa to save the other.
- **Two players:** whoever goes first starts with 1 coin instead of 2.
- **Next game:** the last winner goes first.
- **Never-ending games:** after 200 turns, the player with the most cards wins, then the most coins. This hardly ever happens.
- **Stealing from someone with no coins** is not offered, since it would do nothing.

## The expansion

![The expansion's table: a purple cloth at sunset, every player marked as a Loyalist or a Reformist, and a chest for the reserve beside the treasury.](docs/expansion.png)

The second game combines the *Reformation* expansion with the promo characters. Everything above still holds, plus this:

**Two sides.** Everyone is a Loyalist or a Reformist, alternating around the table at the start. You cannot steal from, assassinate, coup, examine or play the Jester on someone on your own side, and you cannot block their foreign aid. You may still challenge them. Once everyone left is on one side, that protection is gone for all.

| Action | What it does |
|---|---|
| Convert | Pay 1 coin to change your own side, or 2 coins to change someone else's. The coins go to the **reserve**. |
| Embezzle | Take everything in the reserve by claiming you do **not** hold the Duke (or whoever replaces him). |

**New characters.** A game still uses five characters, three copies of each. The Assassin, Captain and Contessa always play. The other two places can change, and you choose who fills them or let the table surprise you:

| Instead of the Duke | Claim it to | Blocks |
|---|---|---|
| Bureaucrat | Take 3 coins and give 1 of them to another player | Foreign aid |
| Speculator | Double your coins, gaining at most 5. If you are caught, the challenger takes all your coins. | Foreign aid |

| Instead of the Ambassador | Claim it to | Blocks |
|---|---|---|
| Inquisitor | Draw a card and put one back. *Or* look at a card a rival picks from their hand, and have them swap it if you like. | Stealing |
| Jester | Take a card from a rival and one from the deck, then give each of them a card back | Stealing, the Jester |
| Socialist | Everyone else gives you a card or a coin. Add a card of your own and keep one. The rest are shuffled with a card from the deck and dealt back. | Stealing |

You can also keep the Duke or the Ambassador and play with the two sides alone.

The printed rules leave some gaps. This table fills them like this:

- **Challenging an embezzler** who tells the truth costs you a card. They prove it by showing their whole hand, which is then swapped for new cards.
- **The Bureaucrat** says who will get the coin when making the claim. It can be anyone.
- **The Socialist** collects from everyone, whatever their side. Someone without coins has to give a card.
- **The Jester** may pass on at most one of the cards already in hand.
- **Cards that only two players should see**, such as the one shown to the Inquisitor, appear only on their screens.

## How strong is it?

Two kinds of test, one flattering and one not.

**Against scripted players.** One seat goes to the bot and all the others to the same kind of opponent. The bottom row is what a player of equal strength would win.

The classic bot:

| Opponents | 2 players | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|
| *Honest*: never bluffs, challenges only certain lies | 83% | 77% | 66% | 56% | 38% |
| *Hustler*: bluffs a lot, challenges on a whim | 76% | 68% | 66% | 65% | 62% |
| *Calculator*: bluffs a lot, counts cards before challenging | 78% | 66% | 59% | 59% | 55% |
| *Random* moves | 83% | 79% | 82% | 86% | 89% |
| **Even odds** | 50% | 33% | 25% | 20% | 17% |

The expansion bot, over all twelve line-ups:

| Opponents | 2 players | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|
| *Honest* | 85% | 77% | 69% | 64% | 48% |
| *Hustler* | 79% | 73% | 74% | 73% | 72% |
| *Calculator* | 79% | 72% | 71% | 71% | 68% |
| *Random* moves | 86% | 87% | 87% | 86% | 87% |
| **Even odds** | 50% | 33% | 25% | 20% | 17% |

The two tables do not say which bot is better. They play different games, against scripted players written separately for each.

The curves below show the first 300 million of the classic bot's 750 million decisions.

![Win rates during the first stage of training at two, four and six players. All climb, fastest in the first 100 million decisions, and level off above even odds.](docs/training.png)

**Against an opponent built to beat it.** An *exploiter* starts as a copy of the bot, then trains with one goal: to find the bot's weak spots, while the bot stands still.

| The exploiter wins | Against the classic bot | Against the expansion bot | Even odds |
|---|---|---|---|
| 2 players, after 40 million decisions | 64% | 59% | 50% |
| 4 players, after 25 million decisions | 29% | 32% | 25% |

In a 200,000-game head-to-head test, the trained copy won **128,155 games (64.08%)** against the classic bot. It bluffed on 50.8% of its role claims, compared with 34.1% for the original. It challenged 12.5% of the original’s claims. The original challenged 20.7% of the copy’s.

These rates include both actions and blocks and are specific to this matchup. The test used ten seeds (100 through 109), 20,000 games each, with the copy in each seat equally often. [The guide](docs/how-it-learns.md#10-how-good-is-it-really) explains why this is the test that matters.

## How it learns

The bot is a small neural network. It receives a list of numbers describing what one player can see and returns a probability for each possible move: 30 in the classic game, 62 in the expansion. Training repeats three steps:

```mermaid
flowchart LR
    A["<b>Play</b><br/>4,096 games at once,<br/>mostly against itself"] --> B["<b>Judge</b><br/>A second network estimates how much<br/>better or worse each move made things"]
    B --> C["<b>Improve</b><br/>Good surprises become more likely,<br/>bad ones less"]
    C --> A
```

The algorithm is **PPO**, the same family used for robots and language models. Coup needs four things on top:

- **Staying unpredictable.** A player who bluffs in a pattern gets caught. The bot earns a small bonus for keeping its options open (*entropy*), which is smaller at bigger tables.
- **A judge that sees everything.** During training only, the judging network sees all the cards, which makes its verdicts less noisy. The playing network never does, so the finished bot cannot cheat.
- **Varied company.** At about 40% of training tables, some seats go to scripted players with random personalities, or to earlier versions of the bot. Otherwise it would expect everyone to think like itself.
- **Memory for habits.** It tracks who has been caught bluffing, who was proven honest and who likes to challenge.

**[docs/how-it-learns.md](docs/how-it-learns.md)** explains every idea from the ground up, points to the code for each and suggests experiments. Start there if you are here to learn reinforcement learning.

## Train your own

```bash
pip install -e ".[train]"
python -m coupbot.train --name mine --millions 300
```

300 million decisions take about 47 minutes on an M1 Pro MacBook. The included classic bot learned from 750 million in three stages, about two hours in all; [the guide](docs/how-it-learns.md#9-four-lessons-from-training-this-bot) tells what went wrong on the way. The expansion bot learned from 300 million with a larger network (`--width 512 --entropy 0.05 0.02`), which takes a little over an hour if the computer has nothing else to do. Training uses an Apple or NVIDIA graphics chip if there is one. For a first look, `--millions 10` finishes in a couple of minutes.

Progress is written to `runs/mine/`:

| File | Contents |
|---|---|
| `policy.npz` | The bot so far, updated as it trains |
| `policy-critic.npz` | The judge, used for resuming and for the chart in the review |
| `log.csv` | Win rates against the scripted players, plus training health (see below) |

```bash
# Play against your bot
COUPBOT_MODEL=runs/mine/policy.npz python -m coupbot.play

# Measure it against the scripted players, or against another bot of the same game
python -m coupbot.evaluate runs/mine/policy.npz
python -m coupbot.evaluate runs/mine/policy.npz --versus models/coupbot.npz

# Draw its learning curves
python -m coupbot.plot runs/mine/log.csv curves.png

# Train an opponent whose only goal is to beat it
python -m coupbot.train --name exploiter --against runs/mine/policy.npz --resume runs/mine/policy.npz \
    --players 2 2 --millions 40 --entropy 0.01 0.001 --lr 2e-4

# Train for the expansion instead. The other commands recognise its bots by themselves.
python -m coupbot.train --game expansion --name reformer --millions 300
```

The options most worth playing with:

| Option | Default | What it does |
|---|---|---|
| `--game` | classic | Which game to learn: `classic` or `expansion` |
| `--millions` | 300 | How many decisions to learn from |
| `--players MIN MAX` | 2 6 | Table sizes to train on |
| `--entropy START END` | 0.05 0.003 | Bonus for unpredictability, at the start and at the end |
| `--crowd` | 0.25 | Share of tables with scripted guests |
| `--old-selves` | 0.15 | Share of tables with earlier versions of the bot |
| `--resume` | | Continue from a saved bot instead of from scratch |
| `--rivals` | | Saved bots to invite as guests, such as exploiters |
| `--turn-cost` | 0.005 | Small price per turn, so games do not stall |
| `--epochs` | 2 | Passes over each batch of games |
| `--lr`, `--lr-end` | 5e-4, 5e-5 | Learning rate, at the start and at the end |
| `--width`, `--depth` | 384, 3 | Size of the networks |

What the training-health columns mean:

| Column | Meaning | Healthy sign |
|---|---|---|
| `entropy` | How spread out the bot's choices are | Falls slowly and stays above zero |
| `critic_r2` | How much of the outcome the judge can explain (1 = all of it) | Rises, then levels off |
| `turns` | Average game length at the largest table size | Settles well below 200; six-player games take about 75, or 90 in the expansion |
| `stalled` | Share of games at that size that hit the 200-turn limit | Close to zero |
| `kl` | How far the policy moved in one update | Small and steady; spikes mean the learning rate is too high |

## Project layout

```
coupbot/
  engine.py      The classic rules, as a fast state machine
  features.py    What a player can see, as numbers
  vecenv.py      Thousands of games stepped together
  model.py       The networks, and a NumPy version for playing
  train.py       Self-play training
  scripted.py    Hand-written players with adjustable personalities
  evaluate.py    Win rates against other players
  plot.py        Learning curves
  games.py       What belongs to each of the two games
  expansion/     The expansion's own rules, view, scripted players and batch of games
  play.py        Starts the web table
  server/        Rooms, WebSockets and the page itself
docs/            The guided tour of the learning method
models/          The two trained bots and their judges
my-cards/        Photos of your own cards (optional)
web/             Packages the solo game for static hosting
tools/           Draws the pixel art and publishes the site
tests/
```

Three design choices explain most of the code:

- **A game is one flat row of integers.** That allows thousands of games in a single array and lets [Numba](https://numba.pydata.org) compile the rules, for millions of moves per second on one core. The web server runs the same file as plain Python, so there is only one version of the rules.
- **Seats are relative.** The network always sees itself first and the others clockwise, so one network can play any chair at any table size.
- **The server sends whole pictures, not changes.** After every move each browser receives everything its player may see. Reconnecting is then the same as connecting.

## Browser build

The public game reuses the server’s rules, table, trained networks and review code. A Web Worker runs Python and NumPy using [Pyodide](https://pyodide.org/). The main thread handles the interface and animation. Only the selected game’s models load. The build includes the runtime and checks downloaded files against pinned hashes.

Run `python3 web/build.py` with Python 3.10+ and curl, then `python3 -m http.server 8080 --directory runs/site` to try it at `http://localhost:8080/`. The build writes to `runs/site/` and keeps reusable downloads in `runs/site-deps/`. It excludes local card photos and training runs.

To update the public game after committing changes, run `./tools/publish_pages.sh`. It rebuilds the site and pushes only that output to the `gh-pages` branch of `origin`. GitHub Pages serves that branch from its root.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

They cover the rules, including the awkward corners such as losing two cards to one Assassin. Thousands of random games check that no card is ever created or lost, and that the game log accounts for every coin. Whole games are checked for leaks: no hidden card, bluff or review reaches another player's browser before the game is over. One test re-deals every hidden card and confirms that the bot's view does not change, which is the proof that it does not cheat. Another confirms that training and the web server describe a game to the bot in exactly the same way. Others play complete games through the real web protocol.

## Limitations

- **It forgets you between games.** The bot adapts to your habits within a game, then starts afresh.
- **At tables of three or more, no strategy is unbeatable.** Two players can gang up on a third, on purpose or by accident.
- **It cannot read faces.** It goes by what people do, not by how they do it.
- **Tables live in memory.** Restarting the server ends the games in progress.

## Credits

Coup was designed by Rikki Tahta. This is an unofficial fan project made to learn about reinforcement learning; it is not affiliated with the game's publishers and does not include their artwork.

The pixel art is original and drawn by code: [`tools/draw_art.py`](tools/draw_art.py) produces every card, courtier and castle wall. Most roles wear the colour they have in the printed game, so the cards are easy to match. The Socialist's orange is a guess. To redraw them, run `pip install pillow` and `python tools/draw_art.py`.

The typefaces are [Jacquard 24](https://fonts.google.com/specimen/Jacquard+24) and [Jersey 15](https://fonts.google.com/specimen/Jersey+15) by the Soft Type Project Authors, under the [SIL Open Font License](coupbot/server/static/fonts/OFL.txt).
