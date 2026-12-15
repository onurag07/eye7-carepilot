import ClinicWorkspace from "@/components/ClinicWorkspace";

export default async function ClinicSlugPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  return <ClinicWorkspace initialSlug={slug} />;
}
