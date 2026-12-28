// Hover and keyboard readouts for the County Trends charts.
//
// Each chart value is also in the data table under the chart, so the page
// works without this script. With the script, a pointer over a chart shows
// the value at that month or bar. A keyboard user can tab to the chart and
// use the arrow keys, and a screen reader announces each value.
//
// The script reads data-label and data-value from the markers that
// app/charts.py writes. It inserts text with textContent only.
(function () {
  "use strict";

  function number(element, name) {
    return parseFloat(element.getAttribute(name)) || 0;
  }

  function init(figure) {
    var svg = figure.querySelector("svg");
    if (!svg || !svg.viewBox || !svg.viewBox.baseVal) {
      return;
    }
    var points = Array.prototype.slice.call(svg.querySelectorAll("[data-label]"));
    if (!points.length) {
      return;
    }
    var isLine = points[0].tagName.toLowerCase() === "circle";
    var crosshair = svg.querySelector(".chart-crosshair");
    var title = svg.querySelector("title");
    var index = -1;

    var tip = document.createElement("div");
    tip.className = "ct-tooltip";
    tip.hidden = true;
    var live = document.createElement("p");
    live.className = "usa-sr-only";
    live.setAttribute("aria-live", "polite");
    figure.appendChild(tip);
    figure.appendChild(live);

    figure.tabIndex = 0;
    figure.setAttribute("role", "group");
    figure.setAttribute(
      "aria-label",
      (title ? title.textContent + ". " : "") + "Use the arrow keys to read the values."
    );

    function anchor(point) {
      if (isLine) {
        return { x: number(point, "cx"), y: number(point, "cy") };
      }
      return { x: number(point, "x") + number(point, "width"), y: number(point, "y") };
    }

    function show(next, announce) {
      if (next < 0 || next >= points.length) {
        return;
      }
      if (index >= 0) {
        points[index].classList.remove("is-active");
      }
      index = next;
      var point = points[index];
      point.classList.add("is-active");

      var box = svg.getBoundingClientRect();
      var frame = figure.getBoundingClientRect();
      var scale = box.width / svg.viewBox.baseVal.width;
      var spot = anchor(point);
      if (crosshair && isLine) {
        crosshair.setAttribute("x1", spot.x);
        crosshair.setAttribute("x2", spot.x);
        crosshair.setAttribute("visibility", "visible");
      }

      tip.textContent = "";
      var value = document.createElement("strong");
      value.textContent = point.getAttribute("data-value");
      var label = document.createElement("span");
      label.textContent = point.getAttribute("data-label");
      tip.appendChild(value);
      tip.appendChild(label);
      tip.hidden = false;
      tip.style.left = box.left - frame.left + figure.scrollLeft + spot.x * scale + "px";
      tip.style.top = box.top - frame.top + spot.y * scale + "px";

      if (announce) {
        live.textContent = point.getAttribute("data-label") + ": " + point.getAttribute("data-value");
      }
    }

    function hide() {
      tip.hidden = true;
      if (crosshair) {
        crosshair.setAttribute("visibility", "hidden");
      }
      if (index >= 0) {
        points[index].classList.remove("is-active");
      }
    }

    // The nearest month for a line, or the nearest bar for a bar chart, so
    // that the pointer does not have to touch a small marker.
    function nearest(event) {
      var box = svg.getBoundingClientRect();
      var scale = box.width / svg.viewBox.baseVal.width;
      var best = 0;
      var distance = Infinity;
      points.forEach(function (point, i) {
        var gap = isLine
          ? Math.abs((event.clientX - box.left) / scale - number(point, "cx"))
          : Math.abs((event.clientY - box.top) / scale - (number(point, "y") + number(point, "height") / 2));
        if (gap < distance) {
          distance = gap;
          best = i;
        }
      });
      return best;
    }

    svg.addEventListener("pointermove", function (event) {
      show(nearest(event), false);
    });
    svg.addEventListener("pointerleave", hide);

    figure.addEventListener("focus", function () {
      show(index < 0 ? points.length - 1 : index, true);
    });
    figure.addEventListener("blur", hide);
    figure.addEventListener("keydown", function (event) {
      var keys = {
        ArrowRight: index + 1,
        ArrowDown: index + 1,
        ArrowLeft: index - 1,
        ArrowUp: index - 1,
        Home: 0,
        End: points.length - 1
      };
      if (event.key in keys) {
        event.preventDefault();
        show(Math.max(0, Math.min(points.length - 1, keys[event.key])), true);
      } else if (event.key === "Escape") {
        hide();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.forEach.call(document.querySelectorAll("[data-chart]"), init);
  });
})();
