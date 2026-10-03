// tini dashboard — #tools/subagents: the Background agents panel (js/agents.js).
// The in-turn sub-agent machinery (specialists, manual spawns) still exists in
// tini/subagents/ and the main agent can delegate through it; it just has no
// page of its own any more — background agents are what this page is for.

function subagentsView(d){
  return `<div id="bg-agents">${typeof bgAgentsHTML === "function" ? bgAgentsHTML() : ""}</div>`;
}
