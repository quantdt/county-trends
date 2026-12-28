// County selector for the static site.
//
// A static host cannot answer "?fips=51059", so this script opens the profile
// page of the selected county. Without JavaScript, the list of all counties
// below the form gives the same links.
document.addEventListener("DOMContentLoaded", function () {
  var form = document.getElementById("county-form");
  if (!form) {
    return;
  }
  form.addEventListener("submit", function (event) {
    var select = form.querySelector("select[name='fips']");
    var base = form.getAttribute("data-profile-base");
    if (!select || !base || !/^[0-9]{5}$/.test(select.value)) {
      return;
    }
    event.preventDefault();
    window.location.assign(base + select.value + "/");
  });
});
