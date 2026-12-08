import { ApiStatus } from "@/components/api-status";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const outputs = [
  {
    title: "Developer Knowledge Base",
    description:
      "Clean Markdown for every page, llms.txt, RAG-ready chunks and metadata, in one ZIP.",
  },
  {
    title: "Plain-language Report",
    description:
      "A 1-5 page summary anyone can read, with every claim linked to its source page. English or Bangla.",
  },
];

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col justify-center gap-10 px-6 py-16">
      <section className="flex flex-col gap-4">
        <ApiStatus />
        <h1 className="text-4xl font-semibold tracking-tight sm:text-5xl">Website Crawler 2027</h1>
        <p className="text-muted-foreground text-lg">
          Turn any website into a developer-ready knowledge base and a plain-language report. Coming
          soon.
        </p>
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        {outputs.map((output) => (
          <Card key={output.title}>
            <CardHeader>
              <CardTitle>{output.title}</CardTitle>
              <CardDescription>{output.description}</CardDescription>
            </CardHeader>
          </Card>
        ))}
      </section>
    </main>
  );
}
