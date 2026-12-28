/*
 * USWDS build — WP-7 (Frontend engineer).
 *
 *   npm install          install the pinned toolchain
 *   npm run init         create the theme Sass entry points in uswds/ (once)
 *   npm run build        compile CSS and copy assets into app/static/
 *
 * Build output lands in app/static/, which is git-ignored because it is
 * generated (Spec section 4.2). A clean checkout must run the build.
 *
 * The package is @uswds/compile. Specification section 4.3 names it
 * "uswds-compile", which does not exist on the registry.
 */

const gulp = require("gulp");
const uswds = require("@uswds/compile");

uswds.settings.version = 3;

// Sass sources that this project owns and edits.
uswds.paths.dist.theme = "./uswds";

// Everything below is build output. All six dist paths are set: leaving any
// one at its default drops files into ./assets, outside app/static, where the
// git-ignore rule for build output does not reach them.
uswds.paths.dist.css = "./app/static/css";
uswds.paths.dist.fonts = "./app/static/fonts";
uswds.paths.dist.img = "./app/static/img";
uswds.paths.dist.js = "./app/static/js";
uswds.paths.dist.components = "./app/static/components";

/*
 * `compile` alone fails on a clean checkout. Its sprite step scans
 * app/static/img/usa-icons, which does not exist until the assets are copied:
 *
 *   Error: ENOENT: no such file or directory, scandir '.../img/usa-icons'
 *
 * app/static is git-ignored build output, so every fresh clone starts without
 * it. `build` copies the assets first, which is what makes the documented
 * command work from clean and satisfies the WP-7 reproducibility criterion.
 */
const build = gulp.series(uswds.copyAssets, uswds.compile);

exports.init = uswds.init;
exports.copyAssets = uswds.copyAssets;
exports.compile = uswds.compile;
exports.build = build;
exports.watch = uswds.watch;
exports.default = build;
