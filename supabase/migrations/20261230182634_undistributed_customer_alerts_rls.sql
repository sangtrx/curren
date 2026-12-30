-- Dated visibility correction: previously public IDs with no customer delivery.
-- Preserve all underlying rows. Never infer eligibility from the sign of realized R.
DO $preflight$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND c.relname='signals'
      AND c.relkind='r' AND c.relrowsecurity
  ) OR NOT EXISTS (
    SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='signals'
      AND policyname='public can read delayed or terminal signals'
      AND permissive='PERMISSIVE' AND cmd='SELECT' AND 'anon'=ANY(roles)
  ) OR NOT EXISTS (
    SELECT 1 FROM pg_policies WHERE schemaname='public' AND tablename='signals'
      AND policyname='withdrawn historical customer alerts hidden from anon'
      AND permissive='RESTRICTIVE' AND cmd='SELECT' AND 'anon'=ANY(roles)
  ) THEN
    RAISE EXCEPTION 'Curren RLS baseline changed; refuse correction';
  END IF;
END $preflight$;

CREATE POLICY "never distributed historical alerts hidden from anon"
ON public.signals AS RESTRICTIVE
FOR SELECT TO anon
USING (
  id <> ALL (ARRAY[
    'sig_014d49067d5085704e88e751',
    'sig_01711e750f3a12389acf23fd',
    'sig_0283c5329cfa8bc904981a13',
    'sig_03adba4d3887f6a28f907222',
    'sig_03e55047354758fdd7b3b20a',
    'sig_03e9d6bcd92dae6ff1c2e8b9',
    'sig_07c5be91380df78b0340d8a2',
    'sig_0aaac1c665c4414f59efde99',
    'sig_0c8e268f14be4fa8c09bd192',
    'sig_0db100a6c4234eb5d041763d',
    'sig_0ecdb0f862718157589dd3f4',
    'sig_0f3a39e02dea0c54f09370af',
    'sig_1148440f28f4c724e11420fd',
    'sig_13e9d9c26c971ab6f1836310',
    'sig_157f31e779619a0ff0793609',
    'sig_1974a186f03e6fa72a25d20a',
    'sig_1a4efe9385755ed897e8bf2a',
    'sig_1a8f557f2180a929516a058c',
    'sig_1c9423a43678913d3e3c3578',
    'sig_1f0c97f7c2b5998662d8c4e0',
    'sig_225cd59e373b1beeed65cb61',
    'sig_227d99444338a576f1677b25',
    'sig_275d3189c43c23ddae0e1d0a',
    'sig_281d55a82c053f6230e31243',
    'sig_31fb99a5eb9a3b13dd693b61',
    'sig_338a9768cf69e8e5df3545ea',
    'sig_34dec3a4fcfa379f70fe5da8',
    'sig_38009935e5b7bde5f9fa5bb4',
    'sig_3b18641b69f07f2730fe4eb5',
    'sig_417ddcd33464af705acb97d8',
    'sig_45404f91e98ebb96d8e7749d',
    'sig_4565cb5ac0023364381bb46f',
    'sig_46ff688408e02d91923002bb',
    'sig_476382c70643b140b7a97a04',
    'sig_48ecf1d4bd8b4ad14704612c',
    'sig_4a38e5e85fbda8205f683501',
    'sig_4d49bba5b884cd91186f9a1c',
    'sig_51fa11d1cb6c5bbb2b2ab2a2',
    'sig_5778e6f7a3e7926b5fd7d1f3',
    'sig_5b61a913b71f1e57bc1eb7b7',
    'sig_5ba117f18de7270c382c4dc9',
    'sig_5d7ac5fe7167ab553b5da685',
    'sig_5dce2ceff02e2b7c0c1787c3',
    'sig_5ec248e6e94907432a9832a3',
    'sig_65444fdabdbd438b531d9c30',
    'sig_6b205463291795caedd04973',
    'sig_70b817d08c1dd18c09150fd2',
    'sig_71357f6a5bfa94a024f54d75',
    'sig_72c421454fd24a5568ce7a46',
    'sig_7b72e0a8c941e3068d24d85d',
    'sig_7e4a85e58593bfe193ab5f84',
    'sig_7efa135f7c2f7ec2a398e25a',
    'sig_7fe9e34c5d83c301829a3ce0',
    'sig_83284a7a81e2fc6725856278',
    'sig_851de2c193c2e41d61ecaca4',
    'sig_86fbd249570d40d4277d8855',
    'sig_8b9cd16e094f48102562cb56',
    'sig_8bcfb0e2490e6f3fc31d705f',
    'sig_8bd3fa6278aee0d0db6dc997',
    'sig_8c5ead5e01e16ecea8c1cebe',
    'sig_8da7363d208bc9651544e4d8',
    'sig_8efb36e9707e7ea485bfd0e8',
    'sig_8fe148550979fcfe8a898dc9',
    'sig_90626dc2d6f5fcf1d94f4add',
    'sig_912416663af6d5ee3515bd66',
    'sig_9234bb3d8c37dfd80616d30d',
    'sig_956863a51d8113493ca3c97d',
    'sig_9735023f667e7ecb0c5b68e4',
    'sig_a26eff1b497432a5cb3c668d',
    'sig_a2d2b7640e08d1a7991134e4',
    'sig_a3bea1a5eee64622829e36ae',
    'sig_a47c438e935d24f3b4ef29d1',
    'sig_a48ee66bad2929be8703a161',
    'sig_a6002249535b525f82dfa299',
    'sig_a7c74d9241e6a0f6b65806bd',
    'sig_aa78d14964928230030b0776',
    'sig_ad11ba4c9b7f8a40601e8ea3',
    'sig_af37be8bb396dbc9ce2010c5',
    'sig_b06a63556b23d02400f5b8cc',
    'sig_b0e2fb1063b2392874120bb5',
    'sig_b19e61a8432f5186a13598e5',
    'sig_b21655bef608d0345d0176c8',
    'sig_b5738cabd5e319b9983816d3',
    'sig_b7ff24a680d1129f7a364a26',
    'sig_bbab5c0c6912af4cbfb17241',
    'sig_bbdb57cc7ddc1b14570acae3',
    'sig_be2388fba53f23ef5411af1c',
    'sig_c9d196f171bbbb1d55cb2cb6',
    'sig_cdba65d6c69045b59370602c',
    'sig_cde2a78838a6bd4aa403db3b',
    'sig_ce5c408073f21740c50b9eee',
    'sig_d0dd1c91497460ffdf3ce552',
    'sig_d2b4b9faedc1ffa05024b917',
    'sig_d553465f1ed245ab662b64ee',
    'sig_d56e5836fb16a1ef7188511f',
    'sig_d8ca5dfd470fddfa9d1d5558',
    'sig_e2549d6e5fa7d66b6a38467e',
    'sig_e496defbc0bcb5cceb6bbdf3',
    'sig_e49b3a304b02b1ab1beb1368',
    'sig_e6b308fc96be9b852e5bcc61',
    'sig_e804f5e23de300a04dc12b74',
    'sig_ebac777ca3e720df846dfeb6',
    'sig_ec1000b272a64e3a98895e56',
    'sig_ec82a7a3279604c2ad645fe1',
    'sig_ec979d1d1ed8c1bb97416a09',
    'sig_ed92a3e442aaf6aae27f5f99',
    'sig_eea380302a452f9380be17fe',
    'sig_efbb608057b493da10e0e570',
    'sig_f461a16b3e9abcda573e5ad4',
    'sig_f46ae084b80a483967e3da81',
    'sig_f5c19b5264b4e890c372d095',
    'sig_f5fa5b14d8144949f9d1a760',
    'sig_f7c5168d17a79da17f157c49',
    'sig_f92fbbc2e00d0e0238f418a3',
    'sig_fbf292e8a032f6259a68ea20',
    'sig_fdd41f293df3847fa424b734',
    'sig_fe6733fd72179f8b366bbda2'
  ]::text[])
);

COMMENT ON POLICY "never distributed historical alerts hidden from anon" ON public.signals
IS 'Dated correction for 117 previously visible but never-distributed records; preserve underlying rows and all other eligible results.';
