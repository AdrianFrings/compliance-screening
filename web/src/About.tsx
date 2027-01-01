import type { World } from './types'
import { formatDate } from './util'

export function About({ world }: { world: World | null }) {
  return (
    <div className="page"><div>
      <h2>The data</h2>
      <p>Companies, owners and EU listings come from the <a href="https://www.opensanctions.org">OpenSanctions</a> collection of {world ? formatDate(world.date) : 'December 2026'}, used under the licence CC BY-NC 4.0. {world && `It covers ${world.counts.companies.toLocaleString('en-GB')} companies and ${world.counts.links.toLocaleString('en-GB')} stakes.`} What a company does and earns comes from <a href="https://www.wikidata.org">Wikidata</a> (CC0) and Wikipedia (<a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>), for a few thousand better known companies. They were matched by official company number, and about 110 well-known ones by hand. The Wikipedia texts were shortened by AI and link to the original. The legal texts come from EUR-Lex, the Council of the EU and gesetze-im-internet.de. The findings for the prepared cases also use public company pages, official notices and press reports.</p>
      <h2>What it can’t tell you</h2>
      <ul>
        <li>Ownership data has gaps and can be out of date. No match is never an all-clear.</li>
        <li>Business figures are often a few years old. The year is always given.</li>
        <li>Being shown here does not mean a company is sanctioned. Only names marked “On the EU list” are listed.</li>
        <li>The tool looks at EU asset freezes. It doesn’t check US or UK sanctions, trade bans or export rules.</li>
        <li>It is a demo, not legal advice.</li>
      </ul>
      <h2>People</h2>
      <p>Only people on an EU asset-freeze list are named. Everyone else appears as “Private person”. Their names were removed before the data was stored, also from the company descriptions.</p>
      <h2>Found a mistake?</h2>
      <p>Please report it through the contact details at <a href="https://adrianfrings.com">adrianfrings.com</a>. A wrong entry will be corrected or removed.</p>
      <h2>Privacy</h2>
      <p>There are no accounts and there is no tracking. Please don’t enter personal data. To be answered, a question is sent to an AI provider through the service OpenRouter, together with the last few questions and answers of the same conversation. This site doesn’t save questions, answers or searches. The site is delivered through Cloudflare, which processes your IP address and the content of requests on the way.</p>
      <p>AI answers cost a little money, so there is a limit per visitor. To enforce it, the site sets one cookie with a random number and makes a hash of your IP address that changes every day. For both, it stores only how much the answers have cost so far. Your decisions are stored only in your browser. “Start over” in the menu deletes them.</p>
    </div></div>
  )
}
