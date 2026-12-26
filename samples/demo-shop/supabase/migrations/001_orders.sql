create table orders (
  id bigint primary key,
  customer_email text not null,
  total numeric not null
);
