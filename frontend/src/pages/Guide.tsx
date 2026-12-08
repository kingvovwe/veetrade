import { PageTitle } from "../components/ui";

const SECTIONS: { title: string; body: string[] }[] = [
  { title: "What this app does", body: [
    "It watches markets for you (crypto, gold, forex) and tells you when its AI sees a setup it likes. Each alert is a trade idea: buy or sell, where to get out, and how likely it is to work.",
    "It never places trades and never touches your money. You decide what to do with an idea.",
  ] },
  { title: "Reading an idea", body: [
    "Buy idea: the AI expects the price to go up. Sell idea: it expects the price to go down.",
    "Start is the price where the idea begins. Take profit is where you'd leave if it works. Stop loss is where you'd leave if it's wrong, to keep the loss small.",
    "Chance it works is the AI's estimate that the price hits take-profit before stop-loss. 60% means it expects to be right about 6 times out of 10 on ideas like this one.",
    "Example: a gold Buy idea starts at 2,000, with stop loss 1,990 and take profit 2,015. If it works you gain 1.5 times what you risked. If it fails you lose 1 times what you risked.",
  ] },
  { title: "What does “R” mean?", body: [
    "R is the amount you risk on one idea. If you risk $10 per idea, then +1R is +$10 and -1R is -$10. +0.30R means you made 30% of what you risked.",
    "Using R lets the app show results without knowing your account size.",
  ] },
  { title: "AI models: training, testing and turning on", body: [
    "An AI model is what spots the setups. You train it on the AI models page: the app downloads past prices, the AI studies the older part, and then it's tested on the newest part, which it has never seen.",
    "If it can't beat guessing on that unseen part (after trading costs), it's marked “not good enough” and left off. That is the app protecting you. Most training runs will end this way, and that's normal.",
    "Turning a model on means the app starts watching its markets and sends you an alert when it finds an idea. Turning it off stops new alerts. Nothing else changes, and no trades are ever placed.",
    "Crypto and gold/forex are trained as separate models, because they behave differently.",
  ] },
  { title: "Can I trust the percentages?", body: [
    "That is what the Track record page is for. Every idea is followed until it reaches take-profit, stop-loss, or times out. The page then checks whether ideas with a “70% chance” really won about 70% of the time.",
    "Give it a few weeks of ideas before trusting it. Don't risk money you can't afford to lose. This app is analysis, not financial advice.",
  ] },
  { title: "Gold and forex", body: [
    "These markets close on weekends, so no new ideas appear then, and prices can jump when markets reopen. The app reads their prices from Twelve Data, which needs a free key on the server.",
  ] },
];

export default function Guide() {
  return (
    <>
      <PageTitle>How it works</PageTitle>
      <div className="grid gap-4 max-w-2xl">
        {SECTIONS.map((s) => (
          <section key={s.title} className="card p-5">
            <h2 className="font-semibold">{s.title}</h2>
            {s.body.map((t) => <p key={t} className="mt-2 leading-relaxed">{t}</p>)}
          </section>
        ))}
      </div>
    </>
  );
}
