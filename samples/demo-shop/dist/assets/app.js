document.getElementById("add").addEventListener("click", () => {
  document.getElementById("status").textContent = "Added to basket";
});
document.getElementById("offer").addEventListener("click", () => {
  window.basket.applyOffer("WELCOME");
});
const ref = new URLSearchParams(location.search).get("ref");
if (ref) document.getElementById("status").innerHTML = "Welcome, friend of " + ref;
