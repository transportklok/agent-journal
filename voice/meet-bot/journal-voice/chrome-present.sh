#!/bin/sh
# Chrome for the Meet page with the Journal tab chosen for presenting by its title, so Meet's Present needs no picker.
exec /opt/google/chrome/chrome --auto-select-tab-capture-source-by-title="Journal Voice presents" --auto-select-desktop-capture-source="Journal Voice presents" "$@"
