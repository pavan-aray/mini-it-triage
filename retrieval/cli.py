from retrieval.articles import ARTICLES
from retrieval.pipeline import build_index, retrieve


def main():
    build_index(ARTICLES)

    query = "My VPN drops after sleep"
    results = retrieve(query)
    print(f"\nQuery: {query!r}")
    for r in results:
        print(
            f"  {r['score']:.4f}  [{r['source_id']}#{r['chunk_index']}]  {r['text'][:60]}…"
        )


if __name__ == "__main__":
    main()
