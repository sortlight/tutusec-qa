create table orders (
  id bigint primary key,
  customer_email text not null,
  total numeric not null
);
alter table orders enable row level security;
create policy "own orders" on orders for select using (auth.jwt() ->> 'email' = customer_email);
