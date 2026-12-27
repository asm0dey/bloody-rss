# "mise run image" builds build/reader first. The image takes that file as it is, so that it is the one that passed the tests.
FROM bellsoft/alpaquita-linux-base:stream-glibc@sha256:dacde4cfa3e28203b4b216997b29a52161cffbc2d0d02ac10cc9d6929b1ef063 AS curl
RUN apk add --no-cache curl ca-certificates \
 && mkdir -p /out/usr/bin /out/data \
 && cp /usr/bin/curl /out/usr/bin/ \
 && ldd /usr/bin/curl | awk '$3 ~ /^\// {print $3}' | grep -vE '/(libc|libm)\.so' | xargs -I{} cp -L --parents {} /out/ \
 && cp -L --parents /etc/ssl/certs/ca-certificates.crt /out/ \
 && chown 10001:10001 /out/data

FROM bellsoft/hardened-base:distroless-glibc@sha256:21eb05be51d10d4559451f82630e6bd74200f06d19e652e68acb3a39ff29e5af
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
