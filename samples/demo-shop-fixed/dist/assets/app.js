document.getElementById("add").addEventListener("click", () => {
  document.getElementById("status").textContent = "Added to basket";
});
document.getElementById("offer").addEventListener("click", () => {
  document.getElementById("status").textContent = "Offer applied";
});
const ref = new URLSearchParams(location.search).get("ref");
if (ref) document.getElementById("status").textContent = "Welcome, friend of " + ref;
