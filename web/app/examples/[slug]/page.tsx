import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ExampleLoader } from "@/components/example-loader";
import { EXAMPLES } from "@/lib/examples";

export function generateStaticParams() {
  return EXAMPLES.map((example) => ({ slug: example.slug }));
}

export async function generateMetadata({
  params,
}: PageProps<"/examples/[slug]">): Promise<Metadata> {
  const { slug } = await params;
  const example = EXAMPLES.find((item) => item.slug === slug);
  return { title: example ? `Example: ${example.title}` : "Example" };
}

export default async function ExamplePage({ params }: PageProps<"/examples/[slug]">) {
  const { slug } = await params;
  const example = EXAMPLES.find((item) => item.slug === slug);
  if (!example) notFound();
  return (
    <main className="mx-auto grid w-full max-w-5xl gap-6 px-4 py-8">
      <p className="text-muted-foreground text-sm print:hidden">
        Example result for {example.url}, saved earlier.{" "}
        <Link href="/" className="underline underline-offset-4">
          Try your own website
        </Link>
      </p>
      <ExampleLoader slug={example.slug} />
    </main>
  );
}
