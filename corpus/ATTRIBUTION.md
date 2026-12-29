# Corpus attribution

The files in `corpus/docs` come from the gRPC documentation website,
Copyright 2015-present gRPC Authors, <https://github.com/grpc/grpc.io>,
commit `e27153c2c6dc2fcb3e6e5711a5cbec6f26ace805`.

- Text: [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/)
- Code samples in the text: [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)

Changes made (see `scripts/build_corpus.py`): only a subset of pages is kept;
front matter, site shortcodes, Mermaid diagrams, images and link targets are
removed. The gRPC Authors do not endorse this project. The MIT license of this
repository does not apply to `corpus/docs`.
