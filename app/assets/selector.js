// County selector for the static site.
//
// A static host cannot answer "?fips=51059", so this script opens the profile
// page of the selected county. The selector is on the selector page and on
// each profile page. Without JavaScript, the list of all counties on the
// selector page gives the same links.
document.addEventListener("DOMContentLoaded", function () {
  var form = document.getElementById("county-form");
  if (!form) {
    return;
  }
  var base = form.getAttribute("data-profile-base");
  var valid = /^[0-9]{5}$/;

  // An old address with ?fips= opens the profile, as the Flask server does.
  var asked = new URLSearchParams(window.location.search).get("fips");
  if (base && asked && valid.test(asked)) {
    window.location.replace(base + asked + "/");
    return;
  }

  form.addEventListener("submit", function (event) {
    var select = form.querySelector("select[name='fips']");
    if (!select || !base || !valid.test(select.value)) {
      return;
    }
    event.preventDefault();
    window.location.assign(base + select.value + "/");
  });
});
