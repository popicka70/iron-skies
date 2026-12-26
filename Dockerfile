# Iron Skies dedicated server.
#
# The build context needs the exported server package in build/server/:
# from ./tools/export_builds.sh, or from a GitHub release (deploy/server/setup.sh).
# The world packs (24 GB) are not in the image: mount them read-only on /packs.
#
# On a VPS use deploy/server/setup.sh. By hand:
#   docker build -t iron-skies-server .
#   docker run -d --init --network host -v /path/to/packs:/packs:ro iron-skies-server

FROM mcr.microsoft.com/dotnet/runtime:10.0

WORKDIR /app

COPY build/server/ /app/
COPY deploy/server/entrypoint.sh /app/entrypoint.sh

EXPOSE 7777/udp

ENV DOTNET_GCgen0size=0x400000
ENV DOTNET_EnableDiagnostics=0
ENV IRON_SKIES_PACKS_DIR=/packs
# Godot writes user:// here; the root file system may be read-only.
ENV XDG_DATA_HOME=/tmp/xdg

# Unprivileged user from the .NET base image (uid 1654).
USER app

HEALTHCHECK --interval=30s --timeout=5s --start-period=180s --retries=3 \
  CMD ["/app/entrypoint.sh", "--healthcheck"]

ENTRYPOINT ["/app/entrypoint.sh"]
