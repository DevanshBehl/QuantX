# Case studies: the detector's CRITICAL episodes

Over 2010–2026, the detector scored seven episodes CRITICAL (SAS ≥ 85) across the 26 assets
([detector_eval.md](../ml/evaluation/detector_eval.md)). Each one is set against public sources
below. None of these sources concludes that the episode was manipulation. The point of the list
is the opposite: **daily price-volume data cannot tell a retail frenzy, earnings news or a market
shock from manipulation**, which is why every alert says so (plan §23).

Price moves are from the stored daily bars (split-adjusted, closing prices); volumes in shares
(units for crypto).

## Four retail-driven ("meme") episodes

### AMC Entertainment, 27 January – 2 February 2021 (peak SAS 89.5 on 28 January)

**Seen in the data:** +18%, +26%, +12% on the 22nd–26th; **+301% on 27 January** on about 120 M
shares (against about 20 M before); −57% the next day, +54%, then −41% on 2 February. Rules R1
(sudden rise), R2 (volume spike), R3 (volatility expansion) and R4 (rapid reversal) fired, and
the pattern label was PUMP_AND_DUMP_PATTERN.

**Public record:** the SEC staff report on the January 2021 episode describes AMC among the
"meme stocks" whose prices rose with intense retail interest and social-media attention, and
does not attribute the moves to manipulation [1][2].

### GameStop, 2 February 2021 (SAS 89.5)

**Seen in the data:** +51% on 22 January, +93% and **+135% on 26–27 January** on 700 M+ shares,
then −44%, +68%, −31% and **−60% on 2 February**.

**Public record:** GameStop is the central case of the SEC staff report. Staff found that
positive retail sentiment, rather than short covering, sustained the weeks-long price rise.
Trading was also shaped by broker trading restrictions in late January. The report made no
finding of manipulation [1][2].

### GameStop, 13–16 May 2024 (peak SAS 89.5 on 16 May)

**Seen in the data:** **+74% on 13 May** and +60% on 14 May, on about 190–210 M shares
(against 25–40 M the week before), then −19%, −30% and −20%.

**Public record:** the rally followed the return to social media of a well-known retail
investor from the 2021 episode after a three-year absence. Trading was halted several times
that day [3].

### Dogecoin, 28–31 January 2021 (peak SAS 87.8 on 30 January)

**Seen in the data:** **+356% on 28 January** on more than 50 times the usual volume, +38% the
next day, then −40%.

**Public record:** contemporary reporting ties the move to a Reddit community (r/SatoshiStreetBets)
encouraging buyers, in the same week as the GameStop rally, together with celebrity posts on
social media [4][5].

## Three news-driven episodes

### Alphabet (Google), 17 July 2015 (SAS 87.8)

**Seen in the data:** **+16% in one day** on about three times the volume of the days before.

**Public record:** the day after Google reported its second quarter of 2015 (revenue up 11% and
costs falling relative to revenue), the shares jumped in after-hours trading and the next
session [6][7]. Earnings news; it looks exactly like the "sudden rise on heavy volume" the rules
look for.

### Bank of America, 8–9 August 2011 (SAS 85.8 on 9 August)

**Seen in the data:** −7% on 5 August, **−20% on 8 August**, **+17% on 9 August**, −11%, +7%,
with volume around 500–680 M shares.

**Public record:** after the close on Friday 5 August 2011, Standard & Poor's lowered the United
States' long-term credit rating from AAA to AA+ for the first time, and markets fell sharply on
the following Monday [8][9]. A market-wide shock; the bank's swings were part of it.

### Bitcoin, 5 January 2017 (SAS 85.7)

**Seen in the data:** +11% to a three-year high on 4 January, then **−12% on 5 January** and
−11% on 6 January, on about twice the usual volume.

**Public record:** in early January 2017, most bitcoin trading volume came from Chinese exchanges.
On 11 January the People's Bank of China announced on-site checks of the largest exchanges,
covering issues including market manipulation and money laundering, and the price fell further
[10][11]. The detector flagged the reversal days earlier. Daily data cannot say what caused it.

## What the episodes show

1. **The detector finds what it was built to find:** sudden, heavily traded moves that reverse.
   The four meme episodes have exactly the shape of the injected pump-and-dump events.
2. **Shape is not intent.** None of the seven has a public finding of manipulation. The
   meme-stock episodes were studied by the SEC without such a finding; three are plainly news.
   A CRITICAL score is a reason to look, not a conclusion.
3. **The veto is still sensible.** Whatever the cause, an asset in such an episode has extreme,
   two-sided risk. Blocking simulated trades during it (SAS ≥ 65) protects the strategy from
   moves the model cannot forecast.

## Sources

1. U.S. Securities and Exchange Commission (2021). *Staff Report on Equity and Options Market
   Structure Conditions in Early 2021*, 14 October 2021.
   https://www.sec.gov/files/staff-report-equity-options-market-struction-conditions-early-2021.pdf
2. U.S. SEC (2021). Press release 2021-212, "SEC Staff Releases Report on Equity and Options
   Market Structure Conditions in Early 2021". https://www.sec.gov/news/press-release/2021-212
3. NPR (13 May 2024). "GameStop surges after meme stock investor 'Roaring Kitty' resurfaces
   online". https://www.npr.org/2024/05/13/1250894105/gamestop-shares-rally-roaring-kitty-keith-gill-meme-stocks-amc-bed-bad-beyond
4. Bloomberg (28 January 2021). "Dogecoin Surges 77% as Retail Fever Pitch Stretches Into
   Crypto". https://www.bloomberg.com/news/articles/2021-01-28/dogecoin-surges-77-as-retail-fever-pitch-stretches-into-crypto
5. CoinDesk (28 January 2021). "WallStreetBets Fever Hits Dogecoin, Price Soars 142%".
   https://www.coindesk.com/markets/2021/01/28/wallstreetbets-fever-hits-dogecoin-price-soars-142/
6. Google Inc. (2015). Form 10-Q for the quarter ended 30 June 2015, filed with the SEC.
   https://www.sec.gov/Archives/edgar/data/1288776/000128877615000035/goog10-qq22015.htm
7. Trefis (17 July 2015). "Google Earnings: Profits Soars As The Company Reins In Cost".
   https://www.trefis.com/stock/goog/articles/305936/google-earnings-profits-soars-as-the-company-reins-in-cost/2015-07-17
8. Congressional Research Service (2011). *Standard & Poor's Downgrade of U.S. Government
   Long-Term Debt* (R41955). https://www.everycrsreport.com/reports/R41955.html
9. PBS NewsHour (5 August 2011). "S&P downgrades U.S. credit rating from AAA for first time".
   https://www.pbs.org/newshour/economy/sp-downgrades-us-credit-rating-from-aaa-for-first-time
10. Fortune (11 January 2017), report on the People's Bank of China's spot checks of bitcoin
    exchanges. https://fortune.com/2017/01/11/bitcoin-pboc-exchanges-spot-checks/
11. Phys.org / AFP (January 2017). "Bitcoin plunges as China investigates exchanges".
    https://phys.org/news/2017-01-bitcoin-plunges-china-exchanges.html

Accessed December 2026. The case studies cite public reporting only and make no claim about any
person.
