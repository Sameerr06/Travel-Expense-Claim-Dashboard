// Page addresses, in one place. Each page is a real HTML file at the site root,
// so a direct link or a browser refresh always loads the right page.
// Paths are relative to the page, not to this module; home and the sign-in
// addresses are absolute so they also work from /employee/ and /reviewer/.

export const ROUTES = {
  home: "/index.html",
  newClaim: "create.html",
  // Both show signin.html (rewrites in vercel.json, dev_server.py and the test server).
  employeeLogin: "/employee",
  reviewerLogin: "/reviewer",
};

export function claimDetailUrl(claimId) {
  return `detail.html?id=${encodeURIComponent(claimId)}`;
}

export function editClaimUrl(claimId) {
  return `create.html?id=${encodeURIComponent(claimId)}`;
}
