// Page addresses, in one place. Each page is a real HTML file at the site root,
// so a direct link or a browser refresh always loads the right page.
// Paths are relative to the page, not to this module.

export const ROUTES = {
  home: "index.html",
  newClaim: "create.html",
  employeeLogin: "employee-login.html",
  reviewerLogin: "reviewer-login.html",
};

export function claimDetailUrl(claimId) {
  return `detail.html?id=${encodeURIComponent(claimId)}`;
}

export function editClaimUrl(claimId) {
  return `create.html?id=${encodeURIComponent(claimId)}`;
}
