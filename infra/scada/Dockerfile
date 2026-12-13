# FUXA 1.3.6 (MIT) with its OPC UA driver built in, instead of fetched from the web interface on first use.
FROM frangoteam/fuxa@sha256:5c6e8d28901c1884610bb35c74e91890cb9ec921018f60d396860e5566354167
RUN npm install --no-audit --no-fund node-opcua@2.149.0
# The container shares the computer's network, to reach the 3D line: serve this computer only.
RUN echo "module.exports.uiHost = '127.0.0.1';" >> settings.default.js
