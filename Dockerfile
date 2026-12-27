# "mise run image" builds build/reader first. The image takes that file as it is, so that it is the one that passed the tests.
FROM bellsoft/alpaquita-linux-base:stream-glibc@sha256:ba9ed60fc1f4c1f0bade1e20935221143c52a0a2a5d622b8d7507f7e51729a75 AS curl
RUN apk add --no-cache curl ca-certificates \
 && mkdir -p /out/usr/bin /out/data \
 && cp /usr/bin/curl /out/usr/bin/ \
 && ldd /usr/bin/curl | awk '$3 ~ /^\// {print $3}' | grep -vE '/(libc|libm)\.so' | xargs -I{} cp -L --parents {} /out/ \
 && cp -L --parents /etc/ssl/certs/ca-certificates.crt /out/ \
 && chown 10001:10001 /out/data

FROM bellsoft/hardened-base:distroless-glibc@sha256:2448855182a648a96f7dd0048321f84f5d84f7d2cfd92c4eef0cee8b779e431e
# So that GitHub shows the image at the repository.
LABEL org.opencontainers.image.source=https://github.com/asm0dey/bloody-rss
# Reader fetches feeds with curl. The base has no package manager.
COPY --from=curl /out/ /
COPY build/reader /app/reader
COPY static /app/static
WORKDIR /app
ENV READER_DATA=/data READER_LISTEN=0.0.0.0:8080 READER_SYNC_LISTEN=0.0.0.0:8081
USER 10001:10001
VOLUME /data
EXPOSE 8080 8081
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --start-interval=2s CMD ["/usr/bin/curl", "-fsS", "-o", "/dev/null", "http://127.0.0.1:8080/healthz"]
ENTRYPOINT ["/app/reader"]
CMD ["serve"]
