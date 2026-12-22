MONEYTREE - how to run
======================
Files (keep all three in the SAME folder / GitHub folder):
  moneytree_app.py   <- the new app (main file)
  investsim_app.py   <- the InvestSim models and Bank Lab (Moneytree reuses them)
  requirements.txt

Local:        pip install -r requirements.txt   then   streamlit run moneytree_app.py
Streamlit Cloud: set "Main file path" to moneytree_app.py, then Reboot app.

Optional: put your own lotus photo next to the app as lotus.jpg (or .png). Moneytree then shows it on the welcome page
instead of the drawn lotus.

Journey: Welcome -> 1 You (chat) -> 2 Risk & reward (decided by the app) -> 3 Portfolio -> 4 Goals plan (SIP + SWP)
         -> 5 Model room -> 6 Research (Bank Lab).
Models:  mean-variance optimisation (SLSQP) + ARDL bounds test (weekly, vs USD/INR, Brent, US 10Y) + SMA 50/200 algo back-test.
Educational only. Not investment advice.

Latest changes:
- Text is black and the app stays light, even if the visitor's laptop or browser is in dark mode.
- Charts redrawn: goal cost, ring chart, goal fan chart, SIP by goal, SWP, efficient frontier, algo back-test.
- Home button at the top and bottom of every page. Answers are kept; use "Continue my journey" to go back.
- The models and their numbers are unchanged.
