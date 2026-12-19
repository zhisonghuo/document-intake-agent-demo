/* What can the signed-in person reach on the demo site? Reads only.
   Open any page of the site as that person, paste this in the browser's console, and compare with proof/permission-test-*.md.
   Expects the state after proof/manual-script.md: PL-014 and X1-sheet in Pricing, CT-101 in Contracts, X9-sheet (the owner's) in Intake. */
(async () => {
  const site = location.pathname.split("/").slice(0, 3).join("/"), headers = { accept: "application/json;odata=nometadata" };
  const get = async (path) => { const r = await fetch(`${site}/_api/web/${path}`, { headers }); return { status: r.status, body: r.ok ? await r.json().catch(() => null) : null }; };
  const open = async (path) => (await fetch(`${site}/_api/web/GetFileByServerRelativeUrl('${site}/${path}')/$value`, { headers })).status;
  const search = async (words) => {
    const query = encodeURIComponent(`${words} path:"${location.origin}${site}"`);
    const r = await fetch(`${site}/_api/search/query?querytext='${query}'&selectproperties='Path'&rowlimit=50&trimduplicates=false`, { headers });
    if (!r.ok) return `error ${r.status}`;
    const rows = (await r.json()).PrimaryQueryResult.RelevantResults.Table.Rows;
    return rows.map((row) => decodeURI(row.Cells.find((c) => c.Key === "Path").Value).split(`${site}/`).pop()).sort();
  };
  const list = async (title) => { const r = await get(`lists/getbytitle('${title}')/items?$select=Id&$top=200`); return r.body ? `${r.body.value.length} items` : `refused (${r.status})`; };
  const me = (await get("currentuser?$select=Title")).body.Title;
  return JSON.stringify({
    "signed in as": me,
    "Pricing library": await list("Pricing"),
    "direct link to PL-014 in Pricing": await open("Pricing/PL-014.pdf"),
    "direct link to X1-sheet in Pricing": await open("Pricing/X1-sheet.pdf"),
    "search by file name PL-014": await search("filename:PL-014"),
    "search by a phrase inside PL-014": await search('"Confirmat screw 7 x 50 mm"'),
    "Approval log": await list("Approval log"),
    "somebody else's file in Intake": await open("Intake/X9-sheet.pdf"),
    "control: direct link to CT-101 in Contracts": await open("Contracts/CT-101.pdf"),
    "control: search by file name CT-101": await search("filename:CT-101"),
  }, null, 1);
})();
